import glob
import os


# [port] optional data_dir so a dataset can live anywhere (upstream: ./data/<dataset>/ relative to cwd)
def _list_path(dataset, data_dir=None, name='list.txt'):
    return os.path.join(data_dir if data_dir else os.path.join('.', 'data', dataset), name)


def get_feature_map(dataset, data_dir=None):
    feature_list = []
    with open(_list_path(dataset, data_dir), 'r') as feature_file:
        for ft in feature_file:
            feature_list.append(ft.strip())

    return feature_list
# graph is 'fully-connect'
def get_fc_graph_struc(dataset, data_dir=None):
    struc_map = {}
    feature_list = []
    with open(_list_path(dataset, data_dir), 'r') as feature_file:
        for ft in feature_file:
            feature_list.append(ft.strip())

    for ft in feature_list:
        if ft not in struc_map:
            struc_map[ft] = []

        for other_ft in feature_list:
            if other_ft is not ft:
                struc_map[ft].append(other_ft)
    
    return struc_map

def get_prior_graph_struc(dataset, data_dir=None):
    feature_file = open(_list_path(dataset, data_dir, 'features.txt'), 'r')

    struc_map = {}
    feature_list = []
    for ft in feature_file:
        feature_list.append(ft.strip())

    for ft in feature_list:
        if ft not in struc_map:
            struc_map[ft] = []
        for other_ft in feature_list:
            if dataset == 'wadi' or dataset == 'wadi2':
                # same group, 1_xxx, 2A_xxx, 2_xxx
                if other_ft is not ft and other_ft[0] == ft[0]:
                    struc_map[ft].append(other_ft)
            elif dataset == 'swat':
                # FIT101, PV101
                if other_ft is not ft and other_ft[-3] == ft[-3]:
                    struc_map[ft].append(other_ft)

    
    return struc_map


if __name__ == '__main__':
    get_graph_struc()
 