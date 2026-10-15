# -*- coding: utf-8 -*-
import pandas as pd
import numpy as np
import torch
import matplotlib.pyplot as plt
from torch.utils.data import DataLoader, random_split, Subset

from sklearn.preprocessing import MinMaxScaler

from util.env import get_device, set_device
from util.preprocess import build_loc_net, construct_data
from util.net_struct import get_feature_map, get_fc_graph_struc
from util.iostream import printsep

from datasets.TimeDataset import TimeDataset


from models.GDN import GDN

from train import train
from test  import test
from evaluate import get_err_scores, get_best_performance_data, get_val_performance_data, get_full_err_scores

import sys
from datetime import datetime

import os
import argparse
from pathlib import Path

import matplotlib.pyplot as plt

import json
import random
import time

class Main():
    def __init__(self, train_config, env_config, debug=False):

        self.train_config = train_config
        self.env_config = env_config
        self.datestr = None

        dataset = self.env_config['dataset']
        # [port] dataset directory is configurable (-data_dir); default is upstream's ./data/<dataset>
        data_dir = self.env_config.get('data_dir') or os.path.join('.', 'data', dataset)
        train_orig = pd.read_csv(os.path.join(data_dir, 'train.csv'), sep=',', index_col=0)
        test_orig = pd.read_csv(os.path.join(data_dir, 'test.csv'), sep=',', index_col=0)

        train, test = train_orig, test_orig

        if 'attack' in train.columns:
            train = train.drop(columns=['attack'])

        feature_map = get_feature_map(dataset, data_dir)
        fc_struc = get_fc_graph_struc(dataset, data_dir)

        set_device(env_config['device'])
        self.device = get_device()

        fc_edge_index = build_loc_net(fc_struc, list(train.columns), feature_map=feature_map)
        fc_edge_index = torch.tensor(fc_edge_index, dtype = torch.long)

        self.feature_map = feature_map

        train_dataset_indata = construct_data(train, feature_map, labels=0)
        test_dataset_indata = construct_data(test, feature_map, labels=test.attack.tolist())


        cfg = {
            'slide_win': train_config['slide_win'],
            'slide_stride': train_config['slide_stride'],
        }

        train_dataset = TimeDataset(train_dataset_indata, fc_edge_index, mode='train', config=cfg)
        test_dataset = TimeDataset(test_dataset_indata, fc_edge_index, mode='test', config=cfg)


        train_dataloader, val_dataloader = self.get_loaders(train_dataset, train_config['seed'], train_config['batch'], val_ratio = train_config['val_ratio'])

        self.train_dataset = train_dataset
        self.test_dataset = test_dataset


        self.train_dataloader = train_dataloader
        self.val_dataloader = val_dataloader
        self.test_dataloader = DataLoader(test_dataset, batch_size=train_config['batch'],
                            shuffle=False, num_workers=0)


        edge_index_sets = []
        edge_index_sets.append(fc_edge_index)

        self.model = GDN(edge_index_sets, len(feature_map), 
                dim=train_config['dim'], 
                input_dim=train_config['slide_win'],
                out_layer_num=train_config['out_layer_num'],
                out_layer_inter_dim=train_config['out_layer_inter_dim'],
                topk=train_config['topk']
            ).to(self.device)



    def run(self):

        # [port] wall time / epochs / peak GPU memory bookkeeping (reporting only)
        t0 = time.time()
        if str(self.device).startswith('cuda'):
            torch.cuda.reset_peak_memory_stats()
        self.train_log = []

        if len(self.env_config['load_model_path']) > 0:
            model_save_path = self.env_config['load_model_path']
        else:
            model_save_path = self.get_save_path()[0]

            self.train_log = train(self.model, model_save_path,
                config = self.train_config,  # [port] was the module-global train_config
                train_dataloader=self.train_dataloader,
                val_dataloader=self.val_dataloader, 
                feature_map=self.feature_map,
                test_dataloader=self.test_dataloader,
                test_dataset=self.test_dataset,
                train_dataset=self.train_dataset,
                dataset_name=self.env_config['dataset']
            )
        
        train_time = time.time() - t0
        # test
        # [port] torch>=2.6 defaults to weights_only=True; be explicit and map to the run device
        self.model.load_state_dict(torch.load(model_save_path, map_location=self.device, weights_only=True))
        best_model = self.model.to(self.device)

        _, self.test_result = test(best_model, self.test_dataloader)
        _, self.val_result = test(best_model, self.val_dataloader)

        summary = self.get_score(self.test_result, self.val_result)

        # [port] extra run summary (stdout + results/<save_path>/<date>.json)
        on_cuda = str(self.device).startswith('cuda')
        epochs_run = len(self.train_log) // max(len(self.train_dataloader), 1)
        summary.update({
            'dataset': self.env_config['dataset'],
            'device': str(self.device),
            'cuda_device': torch.cuda.get_device_name(0) if on_cuda else None,
            'torch': torch.__version__,
            'epochs_run': epochs_run,
            'epochs_max': self.train_config['epoch'],
            'train_time_s': round(train_time, 2),
            'total_time_s': round(time.time() - t0, 2),
            'peak_gpu_mem_mb': round(torch.cuda.max_memory_allocated() / 2**20, 1) if on_cuda else None,
            'model_path': model_save_path,
            'train_config': self.train_config,
        })
        print(f"epochs run: {epochs_run}/{self.train_config['epoch']}  train time: {train_time:.1f}s  "
              f"total: {summary['total_time_s']:.1f}s  peak GPU mem: {summary['peak_gpu_mem_mb']} MB")
        if len(self.env_config['load_model_path']) == 0:
            with open(self.get_save_path()[1], 'w') as f:
                json.dump(summary, f, indent=2)
        self.summary = summary
        return summary

    def get_loaders(self, train_dataset, seed, batch, val_ratio=0.1):
        dataset_len = int(len(train_dataset))
        train_use_len = int(dataset_len * (1 - val_ratio))
        val_use_len = int(dataset_len * val_ratio)
        val_start_index = random.randrange(train_use_len)
        indices = torch.arange(dataset_len)

        train_sub_indices = torch.cat([indices[:val_start_index], indices[val_start_index+val_use_len:]])
        train_subset = Subset(train_dataset, train_sub_indices)

        val_sub_indices = indices[val_start_index:val_start_index+val_use_len]
        val_subset = Subset(train_dataset, val_sub_indices)


        train_dataloader = DataLoader(train_subset, batch_size=batch,
                                shuffle=True)

        val_dataloader = DataLoader(val_subset, batch_size=batch,
                                shuffle=False)

        return train_dataloader, val_dataloader

    def get_score(self, test_result, val_result):

        feature_num = len(test_result[0][0])
        np_test_result = np.array(test_result)
        np_val_result = np.array(val_result)

        test_labels = np_test_result[2, :, 0].tolist()
    
        test_scores, normal_scores = get_full_err_scores(test_result, val_result)

        top1_best_info = get_best_performance_data(test_scores, test_labels, topk=1) 
        top1_val_info = get_val_performance_data(test_scores, normal_scores, test_labels, topk=1)


        print('=========================** Result **============================\n')

        info = None
        if self.env_config['report'] == 'best':
            info = top1_best_info
        elif self.env_config['report'] == 'val':
            info = top1_val_info

        print(f'F1 score: {info[0]}')
        print(f'precision: {info[1]}')
        print(f'recall: {info[2]}\n')

        # [port] also print both variants (upstream prints only the one selected by -report)
        names = ['f1', 'precision', 'recall', 'auc', 'threshold']
        res = {'best': dict(zip(names, map(float, top1_best_info))),
               'val': dict(zip(names, map(float, top1_val_info)))}
        for k, v in res.items():
            print(f"[{k:4s}] F1={v['f1']:.4f} precision={v['precision']:.4f} recall={v['recall']:.4f} "
                  f"AUC={v['auc']:.4f} threshold={v['threshold']:.4f}")
        return res


    def get_save_path(self, feature_name=''):

        dir_path = self.env_config['save_path']
        
        if self.datestr is None:
            now = datetime.now()
            # [port] upstream used '%m|%d-%H:%M:%S'; '|' and ':' are illegal in Windows file names
            self.datestr = now.strftime('%m-%d_%H-%M-%S')
        datestr = self.datestr

        paths = [
            f'./pretrained/{dir_path}/best_{datestr}.pt',
            f'./results/{dir_path}/{datestr}.json',  # [port] was .csv and never written; now the run summary
        ]

        for path in paths:
            dirname = os.path.dirname(path)
            Path(dirname).mkdir(parents=True, exist_ok=True)

        return paths

if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument('-batch', help='batch size', type = int, default=128)
    parser.add_argument('-epoch', help='train epoch', type = int, default=100)
    parser.add_argument('-slide_win', help='slide_win', type = int, default=15)
    parser.add_argument('-dim', help='dimension', type = int, default=64)
    parser.add_argument('-slide_stride', help='slide_stride', type = int, default=5)
    parser.add_argument('-save_path_pattern', help='save path pattern', type = str, default='')
    parser.add_argument('-dataset', help='wadi / swat', type = str, default='wadi')
    parser.add_argument('-device', help='cuda / cpu', type = str, default='cuda')
    parser.add_argument('-random_seed', help='random seed', type = int, default=0)
    parser.add_argument('-comment', help='experiment comment', type = str, default='')
    parser.add_argument('-out_layer_num', help='outlayer num', type = int, default=1)
    parser.add_argument('-out_layer_inter_dim', help='out_layer_inter_dim', type = int, default=256)
    parser.add_argument('-decay', help='decay', type = float, default=0)
    parser.add_argument('-val_ratio', help='val ratio', type = float, default=0.1)
    parser.add_argument('-topk', help='topk num', type = int, default=20)
    parser.add_argument('-report', help='best / val', type = str, default='best')
    parser.add_argument('-load_model_path', help='trained model path', type = str, default='')
    # [port] dataset directory in upstream layout (list.txt, train.csv, test.csv); default ./data/<dataset>
    parser.add_argument('-data_dir', help='dataset directory', type = str, default='')
    # [port] opt-in bitwise-reproducible mode (off = upstream behaviour)
    parser.add_argument('-deterministic', help='torch.use_deterministic_algorithms(True)', action='store_true')

    args = parser.parse_args()

    random.seed(args.random_seed)
    np.random.seed(args.random_seed)
    torch.manual_seed(args.random_seed)
    torch.cuda.manual_seed(args.random_seed)
    torch.cuda.manual_seed_all(args.random_seed)
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True
    os.environ['PYTHONHASHSEED'] = str(args.random_seed)
    if args.deterministic:
        # [port] needed for deterministic cuBLAS; must be set before the first CUDA call
        os.environ.setdefault('CUBLAS_WORKSPACE_CONFIG', ':4096:8')
        torch.use_deterministic_algorithms(True)


    train_config = {
        'batch': args.batch,
        'epoch': args.epoch,
        'slide_win': args.slide_win,
        'dim': args.dim,
        'slide_stride': args.slide_stride,
        'comment': args.comment,
        'seed': args.random_seed,
        'out_layer_num': args.out_layer_num,
        'out_layer_inter_dim': args.out_layer_inter_dim,
        'decay': args.decay,
        'val_ratio': args.val_ratio,
        'topk': args.topk,
    }

    env_config={
        'save_path': args.save_path_pattern,
        'dataset': args.dataset,
        'report': args.report,
        'device': args.device,
        'load_model_path': args.load_model_path,
        'data_dir': args.data_dir,
    }
    

    main = Main(train_config, env_config, debug=False)
    main.run()





