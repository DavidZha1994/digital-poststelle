# -*- coding: utf-8 -*-
# Author: Yu Zha, Machine Learning Researcher at Jaeger Gruppe
# License: MIT
#
# Copyright (c) 2023 Jaeger Gruppe
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
 
import os
import sys
from pathlib import Path

import pandas as pd
import numpy as np
import csv
import joblib
from collections import OrderedDict

import torch
from torch.utils.data import Dataset, DataLoader

from sklearn.preprocessing import LabelEncoder

from transformers import AutoTokenizer

from pytorch_lightning import LightningDataModule

current_script_path = Path(__file__).resolve()
current_dir = current_script_path.parent

sys.path.append(str(current_dir))


def preprocess_data(filepath, save_dir, encoder_dir, config_params):

    base_name = filepath.stem
    processed_data_path = Path(save_dir) / f"{base_name}_tokenized_data.pt"
    encoder_path = Path(encoder_dir) / f"{base_name}_encoders.pkl"

    df = pd.read_csv(filepath, quoting=csv.QUOTE_ALL, encoding='utf-8', dtype=str).dropna()
    
    if not encoder_path.exists():
        major_label_encoder = LabelEncoder()
        major_labels_encoded = major_label_encoder.fit_transform(df['label'].apply(lambda x: x.split('-')[0]))

        global_minor_label_encoder = LabelEncoder()
        minor_labels_encoded = global_minor_label_encoder.fit_transform(df['label'])

        encoder_dir.mkdir(parents=True, exist_ok=True)
        joblib.dump({'major_label_encoder': major_label_encoder, 'global_minor_label_encoder': global_minor_label_encoder}, encoder_path)
    else:
        encoders = joblib.load(encoder_path)
        major_label_encoder = encoders['major_label_encoder']
        global_minor_label_encoder = encoders['global_minor_label_encoder']

    if not processed_data_path.exists():
        tokenizer = AutoTokenizer.from_pretrained(config_params['model_name'])
        texts = df['text'].tolist()

        major_labels_encoded = major_label_encoder.transform(df['label'].apply(lambda x: x.split('-')[0]))

        minor_labels_encoded = global_minor_label_encoder.transform(df['label'])
        
        encoded_inputs = tokenizer.batch_encode_plus(texts, 
                                                     add_special_tokens=True, 
                                                     max_length=config_params['max_document_length'],
                                                     return_token_type_ids=True,
                                                     padding='longest',  
                                                     truncation='longest_first', 
                                                     return_attention_mask=True,
                                                     return_tensors='pt')

        tokenized_data = {
            'input_ids': encoded_inputs['input_ids'],
            'attention_mask': encoded_inputs['attention_mask'],
            'major_labels': torch.tensor(major_labels_encoded, dtype=torch.long),
            'minor_labels': torch.tensor(minor_labels_encoded, dtype=torch.long),
        }

        save_dir.mkdir(parents=True, exist_ok=True)
        torch.save(tokenized_data, processed_data_path)


class CustomDataset(Dataset):
    def __init__(self, processed_dir, base_name, encoder_dir):
        processed_data_path = Path(processed_dir) / f"{base_name}_tokenized_data.pt"
        encoder_path = Path(encoder_dir) / f"{base_name}_encoders.pkl"
        self.data = torch.load(processed_data_path)

        encoders = joblib.load(encoder_path)
        self.major_label_encoder = encoders['major_label_encoder']
        self.global_minor_label_encoder = encoders['global_minor_label_encoder']

    def __len__(self):
        return len(self.data['input_ids'])

    def __getitem__(self, idx):
        item = {
            'input_ids': self.data['input_ids'][idx],
            'attention_mask': self.data['attention_mask'][idx],
            'major_labels': self.data['major_labels'][idx],
            'minor_labels': self.data['minor_labels'][idx],
        }
        
        if 'token_type_ids' in self.data:
            item['token_type_ids'] = self.data['token_type_ids'][idx]
        else:
            item['token_type_ids'] = torch.zeros_like(item['input_ids'])

        return item

        
    def get_samples_per_class(self):
        major_samples = np.bincount(self.data['major_labels'].numpy())
        major_samples_per_class = OrderedDict((self.major_label_encoder.transform([self.major_label_encoder.classes_[i]])[0], major_samples[i]) for i in range(len(major_samples)) if major_samples[i] > 0)

        minor_samples_per_class = OrderedDict()

        for major_class_encoded in np.unique(self.data['major_labels'].numpy()):
            indices = np.where(self.data['major_labels'].numpy() == major_class_encoded)[0]
            minor_labels = self.data['minor_labels'][indices].numpy()
            minor_samples = np.bincount(minor_labels, minlength=len(self.global_minor_label_encoder.classes_))
            minor_samples_dict = OrderedDict((self.global_minor_label_encoder.transform([self.global_minor_label_encoder.classes_[i]])[0], minor_samples[i]) for i in range(len(minor_samples)) if minor_samples[i] > 0)
            minor_samples_per_class[self.major_label_encoder.transform([self.major_label_encoder.classes_[major_class_encoded]])[0]] = minor_samples_dict

        return minor_samples_per_class, major_samples_per_class


class TextClassificationDataModule(LightningDataModule):
    def __init__(self, config_params):
        super().__init__()
        self.config_params = config_params
        self.processed_dir = Path(config_params['data_dir']/'processed')
        self.encoders_dir = Path(config_params['data_dir']/'encoders')
        self.train_dataset = None
        self.val_dataset = None
        self.train_minor_samples_per_class = None
        self.train_major_samples_per_class = None
        self.val_minor_samples_per_class = None
        self.val_major_samples_per_class = None
        self.test_minor_samples_per_class = None
        self.test_major_samples_per_class = None


    def setup(self, stage=None):
        if stage == 'fit' or stage == None:
            train_base_name = 'train_data'
            preprocess_data(Path(self.config_params['data_dir']/f'{train_base_name}.csv'), self.processed_dir, self.encoders_dir, self.config_params)
            self.train_dataset = CustomDataset(self.processed_dir, train_base_name, self.encoders_dir)
            self.train_minor_samples_per_class, self.train_major_samples_per_class = self.train_dataset.get_samples_per_class()
            
            val_base_name = 'val_data'
            preprocess_data(Path(self.config_params['data_dir']/f'{val_base_name}.csv'), self.processed_dir, self.encoders_dir, self.config_params)
            self.val_dataset = CustomDataset(self.processed_dir, val_base_name, self.encoders_dir)
            self.val_minor_samples_per_class, self.val_major_samples_per_class = self.val_dataset.get_samples_per_class()

        if stage == 'test' or stage is None:
            test_base_name = 'test_data'
            preprocess_data(Path(self.config_params['data_dir']/f'{test_base_name}.csv'), self.processed_dir, self.encoders_dir, self.config_params)
            self.test_dataset = CustomDataset(self.processed_dir, test_base_name, self.encoders_dir)
            self.test_minor_samples_per_class, self.test_major_samples_per_class = self.test_dataset.get_samples_per_class()

    def train_dataloader(self):
        return DataLoader(
            self.train_dataset, 
            batch_size=self.config_params['batch_size'], 
            shuffle=True, 
            num_workers=os.cpu_count(), 
            persistent_workers=True if os.cpu_count() > 0 else False
        )

    def val_dataloader(self):
        return DataLoader(
            self.val_dataset, 
            batch_size=self.config_params['batch_size'], 
            shuffle=False, 
            num_workers=os.cpu_count(), 
            persistent_workers=True if os.cpu_count() > 0 else False
        )
    
    def test_dataloader(self):
        return DataLoader(
            self.test_dataset, 
            batch_size=self.config_params['batch_size'], 
            shuffle=False, 
            num_workers=os.cpu_count(), 
            persistent_workers=True if os.cpu_count() > 0 else False
        )
    
    def get_class_stats(self):
        return {
            'train_minor_samples_per_class': self.train_minor_samples_per_class,
            'train_major_samples_per_class': self.train_major_samples_per_class,
            'val_minor_samples_per_class': self.val_minor_samples_per_class,
            'val_major_samples_per_class': self.val_major_samples_per_class,
            'test_minor_samples_per_class': self.test_minor_samples_per_class,
            'test_major_samples_per_class': self.test_major_samples_per_class,
        }

if __name__ == '__main__':

    config_params = {
        "data_dir" : Path(f'Dataset/JaegerCloud_Data_2024/Data/strat_all_comb_no_dom_att_info'),
        "model_name": "bert-base-german-cased",
        "max_document_length": 1200,
        "segment_length" : 200,
        "overlap" : 50,
        "epochs" : 100,
        "batch_size": 8,
        "learning_rate": 2e-5,
        "dropout_p" : 0.5,
        "accumulate_grad_batches" : 1,
        "feature_extraction" : False,
    }
    #train_dloader, train_samples_per_class = load_data(
    #    'train_data', batch_size = batch_size, shuffle=True)

    data_module = TextClassificationDataModule(config_params)
    data_module.setup()

    class_stats = data_module.get_class_stats()
    #print(major_weights_normalized)
    #data_module.setup('val')

    print(class_stats)
    # train_dloader = data_module.train_dataloader()
    # sample_batch = next(iter(train_dloader))
    # print('sample_batch:', 
    #   sample_batch['input_ids'].size(), 
    #   sample_batch['token_type_ids'].size(), 
    #   sample_batch['attention_mask'].size(),
    #   sample_batch['input_ids'].dtype, 
    #   sample_batch['major_labels'].size(),
    #   sample_batch['major_labels'].dtype,
    #   sample_batch['minor_labels'].size(),
    #   sample_batch['minor_labels'].dtype)
    # tokenizer = AutoTokenizer.from_pretrained(model_name)

    # input_ids = first_batch['input_ids']
    # decoded_texts = [tokenizer.decode(ids, skip_special_tokens=True) for ids in input_ids]

    # print("Decoded Texts:")
    # for text in decoded_texts:
    #     print(text)