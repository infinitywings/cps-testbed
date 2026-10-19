"""Factory-specific upstream GDN fit with explicit whole-episode validation.

Each TimeDataset is constructed separately; no training or forecast window
crosses a plant reset. Normalization uses training data; forecast error scale
uses only reserved model-validation episodes, never threshold/evaluation data.
"""
import hashlib
import json
from pathlib import Path
import numpy as np
from .adapters.detectors import downsample


def fit(telemetry, features, output, *, sample_seconds=10, fit_episodes=4, epochs=30, seed=17):
    from sim.bench.gdn_batch import gdn
    import torch
    import pandas as pd
    from torch.utils.data import ConcatDataset,DataLoader
    if len(telemetry)<=fit_episodes or fit_episodes<1:raise ValueError('Distinct fit and model-validation episodes required')
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    torch.set_num_threads(1)
    gdn._seed_all(seed,True);gdn._env.set_device('cpu')
    x=downsample(telemetry,sample_seconds)
    lo=x[:fit_episodes].min(axis=(0,1));span=x[:fit_episodes].max(axis=(0,1))-lo
    span[span==0]=1.
    scaled=(x-lo)/span
    hp={**gdn.DEFAULT_HPARAMS,'seed':seed,'epoch':epochs,'slide_win':5,'dim':32,'batch':128,
        'topk':5,'device':'cpu','scale':'minmax','deterministic':True}
    edge=torch.tensor(gdn.build_loc_net(gdn._fc_struc(features),list(features),feature_map=list(features)),dtype=torch.long)
    datasets=[]
    for row in scaled:
        frame=pd.DataFrame(row,columns=features)
        datasets.append(gdn.TimeDataset(gdn.construct_data(frame,features,labels=0),edge,mode='test',
            config={'slide_win':hp['slide_win'],'slide_stride':1}))
    training=ConcatDataset(datasets[:fit_episodes]);validation=ConcatDataset(datasets[fit_episodes:])
    train=DataLoader(training,batch_size=hp['batch'],shuffle=True,num_workers=0)
    val=DataLoader(validation,batch_size=hp['batch'],shuffle=False,num_workers=0)
    net=gdn.GDN([edge],len(features),dim=hp['dim'],input_dim=hp['slide_win'],out_layer_num=hp['out_layer_num'],
        out_layer_inter_dim=hp['out_layer_inter_dim'],topk=hp['topk']).to('cpu')
    temporary=output/'best_weights.pt'
    losses=gdn._train_mod.train(net,str(temporary),config=hp,train_dataloader=train,val_dataloader=val,feature_map=features)
    net.load_state_dict(torch.load(temporary,map_location='cpu',weights_only=True))
    pred,gt=gdn._predict(net,val,'cpu')
    detector=gdn.GDNDetector(net,list(features),hp,edge,pred,gt,0.,{'min':lo.tolist(),'scale':span.tolist()},
        {'training_method':'whole_episode_split_no_boundary_crossing','fit_episodes':fit_episodes,
         'validation_episodes':len(telemetry)-fit_episodes,'n_train_windows':len(training),'n_val_windows':len(validation),'train_loss':losses})
    # Runner uses its separate clean calibration; no validation-max threshold
    # from concatenated episodes is used as a decision threshold.
    gdn.save(detector,str(output/'model.pt'))
    temporary.unlink()
    return {'checkpoint':str(output/'model.pt'),'sha256':hashlib.sha256((output/'model.pt').read_bytes()).hexdigest(),
        'features':list(features),'sample_seconds':sample_seconds,'hparams':hp,'history':detector.history}
