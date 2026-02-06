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

import torch
import torch.nn as nn
import torch.nn.functional as F

from transformers import AutoModel, AutoConfig
from transformers import get_linear_schedule_with_warmup
from torch.optim.lr_scheduler import CosineAnnealingLR

from torchmetrics import Accuracy, Precision, Recall, F1Score, ConfusionMatrix, MetricCollection
import pytorch_lightning as pl
from pytorch_lightning.callbacks import EarlyStopping, ModelCheckpoint, LearningRateMonitor
from pytorch_lightning.loggers import TensorBoardLogger
from pytorch_lightning.tuner import Tuner

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import seaborn as sns

import sys
from datetime import datetime
import math

from pathlib import Path
current_script_path = Path(__file__).resolve()
current_dir = current_script_path.parent

sys.path.append(str(current_dir))

from prepare_data import *

class DynamicHierarchicalFocalLoss(nn.Module):
    def __init__(self, gammas=None, alphas=None):
        super().__init__()
        self.gammas = gammas
        self.alphas = alphas

    def focal_loss(self, inputs, targets, gammas, alphas):
        BCE_loss = F.cross_entropy(inputs, targets, reduction='none')
        pt = torch.exp(-BCE_loss)
        
        #gamma_t = torch.tensor([gammas[t.item()] for t in targets], dtype=torch.float32, device=inputs.device)
        alpha_t = torch.tensor([alphas[str(t.item())] for t in targets], dtype=torch.float32, device=inputs.device)
        
        #F_loss = alpha_t * ((1 - pt) ** gammas) * BCE_loss
        F_loss = ((1 - pt) ** gammas) * BCE_loss
        return F_loss.mean()

    def forward(self, logits_major, targets_major, logits_dict_minor, local_targets_minor, device, dynamic_alpha):
        gammas_major = self.gammas['major']
        alphas_major = self.alphas['major']
        focal_loss_major = self.focal_loss(logits_major, targets_major, gammas_major, alphas_major)

        minor_loss_total = torch.tensor(0.0, device=device)
        minor_class_count = 0

        preds_major = torch.argmax(logits_major, dim=1)
        correct_major = preds_major == targets_major
        
        for idx, (pred_major, correct) in enumerate(zip(preds_major, correct_major)):
            if correct:
                str_major_label = str(pred_major.item())
                if str_major_label in logits_dict_minor:
                    logits_minor_all = logits_dict_minor[str_major_label]

                    logits_minor = logits_minor_all[:, idx, :]
                    gammas_minor = self.gammas['minor'][str_major_label]
                    alphas_minor = self.alphas['minor'][str_major_label]
                    focal_loss_minor = self.focal_loss(logits_minor, local_targets_minor[idx].unsqueeze(0), gammas_minor, alphas_minor)
                    minor_loss_total += focal_loss_minor
                    minor_class_count += 1

        if minor_class_count > 0:
            minor_loss_total /= minor_class_count

        total_loss = dynamic_alpha * focal_loss_major + (1 - dynamic_alpha) * minor_loss_total
        #total_loss = focal_loss_major + minor_loss_total
        return {
            'total_loss': total_loss,
            'focal_loss_major': focal_loss_major.detach(),
            'minor_loss_total': minor_loss_total.detach(),
            'correct_major': correct_major.detach(),
            'minor_class_count': minor_class_count
        }


class BertLSTMHMCNWithOverlap(nn.Module):
    def __init__(self, config_params, minor_samples_per_class, major_samples_per_class):
        super(BertLSTMHMCNWithOverlap, self).__init__()
        self.config_params = config_params
        model_name = self.config_params['model_name']
        self.segment_length = self.config_params['segment_length']
        self.overlap = self.config_params['overlap']

        dropout_p_major = config_params["dropout_p"]["major"]
        dropout_p_minor = config_params["dropout_p"]["minor"]

        self.config = AutoConfig.from_pretrained(model_name)
        self.bert = AutoModel.from_pretrained(model_name)

        if self.config_params['feature_extraction']:
            for param in self.bert.parameters():
                param.requires_grad = False

        num_major_classes = len(major_samples_per_class)
        self.d_model = self.config.hidden_size
        self.bi_lstm = nn.LSTM(input_size=self.d_model, 
                               hidden_size=self.d_model // 2, 
                               num_layers=2,  # 使用两层LSTM
                               dropout=0.2,   # 在LSTM层之间应用50%的Dropout
                               bidirectional=True, 
                               batch_first=True)
        
        self.major_attn = nn.Sequential(
            nn.Linear(self.d_model, self.d_model),
            nn.Tanh(),
            nn.Linear(self.d_model, 1, bias=False),
            nn.Softmax(dim=1)
        )
        
        self.major_fc = nn.Sequential(
            nn.Dropout(p=dropout_p_major),
            nn.Linear(self.d_model, num_major_classes)
        )
        self.minor_attn = nn.Sequential(
            nn.Linear(self.d_model * 2, self.d_model),
            nn.Tanh(),
            nn.Linear(self.d_model, 1, bias=False),
            nn.Softmax(dim=1)
        )
        self.minor_classifiers = nn.ModuleDict()
        for major_class, minor_class_count in minor_samples_per_class.items():
            if len(minor_class_count) > 1:
                dropout_p_for_minor = dropout_p_minor[str(major_class)]
                self.minor_classifiers[str(major_class)] = nn.Sequential(
                    nn.Dropout(p=dropout_p_for_minor),
                    nn.Linear(self.d_model * 2, len(minor_class_count))
                )

    def get_segments_by_overlap_split(self, input_ids, token_type_ids, attention_mask):
        doc_len = input_ids.shape[1]
        segment_size = self.segment_length - self.overlap
        pad_token_id = 0 

        all_start_indices = torch.arange(0, doc_len, segment_size)
        valid_start_indices = all_start_indices[all_start_indices + self.overlap < doc_len]

        split_inputs = []
        for idx in valid_start_indices:
            end_idx = torch.clamp(idx + self.segment_length, max=doc_len)
            segment_input_ids = input_ids[:, idx:end_idx]
            if not torch.all(segment_input_ids == pad_token_id):
                inp_seg = {
                    'input_ids': segment_input_ids,
                    'token_type_ids': token_type_ids[:, idx:end_idx],
                    'attention_mask': attention_mask[:, idx:end_idx]
                }
                split_inputs.append(inp_seg)
        return split_inputs

    def forward(self, batch_data):
        input_ids = batch_data['input_ids']
        token_type_ids = batch_data.get('token_type_ids', None)
        attention_mask = batch_data['attention_mask']
        split_inputs = self.get_segments_by_overlap_split(input_ids, token_type_ids, attention_mask)

        self.bi_lstm.flatten_parameters()
        pooled_outputs = []
        for seg_inp in split_inputs:
            outputs = self.bert(**seg_inp) # [b, seg_len, 768] [b, 768]
            pooled_out = outputs.pooler_output
            pooled_outputs.append(pooled_out.unsqueeze(1)) # [b,768]=>[b,1,768]

        pooled_outputs = torch.cat(pooled_outputs, dim=1) # [b, 1, 768]=>[b, num_seg, 768]
        lstm_output, _ = self.bi_lstm(pooled_outputs) # [b,num_seg,768]=>[b,num_seg,768], [b,2,d_model//2]

        attn_weights = self.major_attn(lstm_output).transpose(1, 2) # [b, num_seg, 768]=>[b,num_seg,1]=>[b,1,num_seg]
        major_attn_output = torch.bmm(attn_weights, lstm_output).squeeze(1) # =>[b,1,768]=>[b,768]
        major_logits = self.major_fc(major_attn_output) # [b,768]=>[b,num_classes]

        minor_logits_dict = {str(key): torch.Tensor() for key in self.minor_classifiers.keys()}
        for key, classifier in self.minor_classifiers.items():
            major_attn_output_expanded = major_attn_output.unsqueeze(1).expand(-1, lstm_output.size(1), -1)
            combined_feature = torch.cat([major_attn_output_expanded, lstm_output], dim=2)
            attn_weights = self.minor_attn(combined_feature).transpose(1, 2)
            attn_output = torch.bmm(attn_weights, combined_feature)
            minor_logits = classifier(attn_output.squeeze(1))

            if minor_logits_dict[str(key)].nelement() == 0:
                minor_logits_dict[str(key)] = minor_logits.unsqueeze(0)
            else:
                minor_logits_dict[str(key)] = torch.cat((minor_logits_dict[str(key)], minor_logits.unsqueeze(0)), dim=0)

        return major_logits, minor_logits_dict
    
class TextClassificationModel(pl.LightningModule):
    def __init__(self, config_params):
        super().__init__()
        self.save_hyperparameters()

        self.minor_samples_per_class = self.hparams.config_params['class_stats']['train_minor_samples_per_class']
        self.major_samples_per_class = self.hparams.config_params['class_stats']['train_major_samples_per_class']

        self.model = BertLSTMHMCNWithOverlap(
            self.hparams.config_params,
            self.hparams.config_params['class_stats']['train_minor_samples_per_class'],
            self.hparams.config_params['class_stats']['train_major_samples_per_class']
        )

        self.learning_rate = self.hparams.config_params['learning_rate']

        encoder_path = './train_data_encoders.pkl'
        #encoders = joblib.load(encoder_path)
        #self.major_label_encoder = encoders['major_label_encoder']
        #self.minor_label_encoder = encoders['global_minor_label_encoder']
        self.metrics = None
        self.num_training_steps = None

        self.adjusted_loss_fn = None

        self.example_input_array = None
        
        self.dynamic_alpha = 1.0

        self.correct_major_count = 0

        self.total_samples = {'train' : 0, 
                                     'val' : 0}

        self.both_correct_count = {'train' : 0, 
                                     'val' : 0}


        self.total_loss_epoch = {'train' : [], 
                                  'val' : []}

        self.focal_loss_major_epoch = {'train' : [], 
                                        'val' : []}

        self.focal_loss_minor_avg_epoch = {'train' : [], 
                                            'val' : []}



        self.training_step_outputs =[]
        self.validation_step_outputs =[]

    def setup(self, stage=None):
        major_num_classes = len(self.major_samples_per_class)
        minor_num_classes_per_major = {
            major_class: len(minor_classes)
            for major_class, minor_classes in self.minor_samples_per_class.items()
        }
        self.metrics = CustomMetrics(major_num_classes, minor_num_classes_per_major, device=self.device)
        gammas = self.calculate_gammas(self.minor_samples_per_class,
                                            self.major_samples_per_class)
        alphas = self.calculate_alphas(self.minor_samples_per_class,
                                            self.major_samples_per_class)

        self.adjusted_loss_fn = DynamicHierarchicalFocalLoss(gammas=gammas, alphas=alphas)

        if stage == 'fit':
            train_loader = self.trainer.datamodule.train_dataloader()
            self.total_samples['train'] = len(train_loader.dataset)
            val_loader = self.trainer.datamodule.val_dataloader()
            self.total_samples['val'] = len(val_loader.dataset)

            batch = next(iter(train_loader))
            self.example_input_array = [batch]
        elif stage == 'validate':
            val_loader = self.trainer.datamodule.val_dataloader()
            self.total_samples['val'] = len(val_loader.dataset)


    def forward(self, batch):
        return self.model(batch)
    

    def alpha_mapping(self, samples_per_class, epsilon=1e-6):
        total_samples = sum(samples_per_class.values())  # 计算总样本数
        proportions = {cls: count / total_samples for cls, count in samples_per_class.items()}  # 计算每个类别的样本比例
        
        # 添加epsilon防止除0
        inverse_proportions = {cls: 1 / (prop + epsilon) for cls, prop in proportions.items()}  # 计算比例的倒数
        log_inverses = {cls: math.log(inv_prop) for cls, inv_prop in inverse_proportions.items()}  # 对比例的倒数取对数
        
        max_log_inverse = max(log_inverses.values())  # 获取最大的对数倒数值
        min_log_inverse = min(log_inverses.values())  # 获取最小的对数倒数值

        # 如果最大值等于最小值，意味着所有类的样本数量一致，此时可以直接返回等权重
        if max_log_inverse == min_log_inverse:
            return {cls: 1.0 for cls in samples_per_class}

        # 标准化到[0.1, 1]区间，确保没有类的权重太低
        alphas = {cls: 0.95 * ((log_inv - min_log_inverse) / (max_log_inverse - min_log_inverse)) + 0.05 for cls, log_inv in log_inverses.items()}
        return alphas

    def calculate_alphas(self, minor_samples_per_class, major_samples_per_class):
        minor_alphas = {}
        for major_class, minors in minor_samples_per_class.items():
            if len(minors) > 2:
                local_labels = []
                alpha_values = self.alpha_mapping(minors)
                minor_class_mapping = list(minors.keys())
                for minor_class in minor_class_mapping:
                    local_label = minor_class_mapping.index(minor_class)
                    local_labels.append(local_label)
                minor_alphas[str(major_class)] = {str(local_label): alpha_values[minor_class] for local_label, minor_class in zip(local_labels, minor_class_mapping)}

        major_alphas = self.alpha_mapping(major_samples_per_class)
        major_alphas = {str(key): value for key, value in major_alphas.items()}
        
        alphas = {
            'major': major_alphas,
            'minor': minor_alphas
        }
        return alphas

    
    def calculate_gammas(self, minor_samples_per_class, major_samples_per_class):
        def compute_gamma(samples_per_class):
            total_samples = sum(samples_per_class.values())
            proportions = [count / total_samples for count in samples_per_class.values()]
            mean = np.mean(proportions)
            std_dev = np.std(proportions)
            cv = std_dev / mean if mean > 0 else 0
            gamma = self.gamma_mapping(cv)
            return gamma

        minor_gammas = {}
        for major_class, minors in minor_samples_per_class.items():
            gamma_value = compute_gamma(minors)  # 只计算一个 gamma 值
            minor_gammas[str(major_class)] = gamma_value  # 直接赋值

        major_gammas = compute_gamma(major_samples_per_class)
        

        gammas = {
            'major': major_gammas,
            'minor': minor_gammas
        }
        return gammas


    def gamma_mapping(self, cv):
        min_gamma = self.hparams.config_params['min_gamma']
        max_gamma = self.hparams.config_params['max_gamma']
        cv = min(max(cv, 0), 1)  # Ensure CV is within [0, 1]
        gamma = min_gamma + (max_gamma - min_gamma) * cv
        return round(gamma, 2)


    def calculate_cv(self, samples_dict):
        # 计算 CV
        samples = list(samples_dict.values())[0]  # 采用单个样本集合
        mean = np.mean(samples)
        std_dev = np.std(samples)
        cv = std_dev / mean if mean > 0 else 0
        return cv


    def map_minor_labels_to_local(self, minor_labels, major_labels):
        local_minor_labels = []
        for minor_label, major_label in zip(minor_labels, major_labels):
            minor_class_mapping = list(self.minor_samples_per_class[major_label.item()].keys())
            if minor_label.item() in minor_class_mapping:
                local_label = minor_class_mapping.index(minor_label.item())
            else:
                local_label = -1
            local_minor_labels.append(local_label)
        return torch.tensor(local_minor_labels, dtype=torch.long, device=minor_labels.device)


    def log_metrics(self, metrics, prefix=''):
        for key, value in metrics.items():
            if isinstance(value, dict):
                if key == 'minor':
                    for minor_key, minor_value in value.items():
                        new_prefix = f'{prefix}_{key}{minor_key}_'
                        self.log_metrics(minor_value, new_prefix)
                else:
                    new_prefix = f'{prefix}_{key}_'
                    self.log_metrics(value, new_prefix)
            elif isinstance(value, (int, float)):
                metric_name = f'{prefix}{key}'
                metric_parts = metric_name.rstrip('_').split('_')

                tag = '_'.join(metric_parts[1:])
                metric_name = '_'.join(metric_parts)

                self.log(metric_name, value)

            else:
                continue


    def training_step(self, batch):
        major_labels = batch['major_labels']
        minor_labels = batch['minor_labels']
        logits_major, logits_dict_minor = self(batch)
        preds_major = torch.argmax(logits_major, dim=1)
        correct_major = preds_major == major_labels

        self.correct_major_count += correct_major.sum().item()


        local_minor_labels = self.map_minor_labels_to_local(minor_labels, major_labels)

        loss_outputs = self.adjusted_loss_fn(logits_major, major_labels, logits_dict_minor, local_minor_labels, self.device, self.dynamic_alpha)


        self.log('train_loss', loss_outputs['total_loss'])
        self.log('train_focal_loss_major', loss_outputs['focal_loss_major'])
        self.log('train_minor_loss_total', loss_outputs['minor_loss_total'])

        self.total_loss_epoch['train'].append(loss_outputs['total_loss'].item())
        self.focal_loss_major_epoch['train'].append(loss_outputs['focal_loss_major'].item())
        self.focal_loss_minor_avg_epoch['train'].append(loss_outputs['minor_loss_total'].item())


        metrics, both_correct_count = self.metrics.compute_metrics(logits_major, major_labels, loss_outputs['correct_major'], logits_dict_minor, local_minor_labels)
        self.both_correct_count['train'] += both_correct_count

        self.training_step_outputs.append(metrics)
        self.log_metrics(metrics, 'train')

        return loss_outputs['total_loss']


    def validation_step(self, batch):
        major_labels = batch['major_labels']
        minor_labels = batch['minor_labels']
        logits_major, logits_dict_minor = self(batch)

        local_minor_labels = self.map_minor_labels_to_local(minor_labels, major_labels)
        
        loss_outputs = self.adjusted_loss_fn(logits_major, major_labels, logits_dict_minor, local_minor_labels, self.device, self.dynamic_alpha)

        self.log('val_loss', loss_outputs['total_loss'])
        self.log('val_focal_loss_major', loss_outputs['focal_loss_major'])
        self.log('val_minor_loss_total', loss_outputs['minor_loss_total'])

        self.total_loss_epoch['val'].append(loss_outputs['total_loss'].item())
        self.focal_loss_major_epoch['val'].append(loss_outputs['focal_loss_major'].item())
        self.focal_loss_minor_avg_epoch['val'].append(loss_outputs['minor_loss_total'].item())

        metrics, both_correct_count = self.metrics.compute_metrics(logits_major, major_labels, loss_outputs['correct_major'], logits_dict_minor, local_minor_labels)
        self.both_correct_count['val'] += both_correct_count

        self.validation_step_outputs.append(metrics)
        self.log_metrics(metrics,'val')
        
        return loss_outputs['total_loss']


    def configure_optimizers(self):
        # train_loader = self.trainer.datamodule.train_dataloader()
        # total_samples = len(train_loader.dataset)
        # batch_size = train_loader.batch_size

        # total_batches_per_epoch = total_samples // batch_size
        # if total_samples % batch_size != 0:
        #     total_batches_per_epoch += 1

        # effective_batches_per_epoch = total_batches_per_epoch // self.trainer.accumulate_grad_batches
        # if total_batches_per_epoch % self.trainer.accumulate_grad_batches != 0:
        #     effective_batches_per_epoch += 1

        #self.num_training_steps = effective_batches_per_epoch * self.hparams.config_params['epochs']

        if self.hparams.config_params['feature_extraction']:
            params_to_update = []
            print("Parameters to update:")
            for name, param in self.named_parameters():
                if param.requires_grad:
                    params_to_update.append(param)
                    print("\t", name)
        else:
            params_to_update = self.parameters()
            print("Updating all parameters")

        optimizer = torch.optim.AdamW(params_to_update, lr=self.learning_rate)
        #scheduler = get_linear_schedule_with_warmup(optimizer, num_warmup_steps=self.num_training_steps // 10, num_training_steps=self.num_training_steps)
        total_steps = self.trainer.estimated_stepping_batches
        scheduler = CosineAnnealingLR(optimizer, T_max=total_steps/4, eta_min=1e-6) 

        # scheduler = {
        #     'scheduler': torch.optim.lr_scheduler.ReduceLROnPlateau(
        #         optimizer,
        #         mode='min',           # 减小模式，因为我们监控的是损失，损失越小越好
        #         factor=0.1,           # 学习率减少的因子
        #         patience=5,           # 5个 epochs 没有改善则调整学习率
        #         verbose=True,
        #         threshold=0.0001,     # 这个阈值决定了何时认为性能没有提升，即实际改善必须大于 threshold
        #         threshold_mode='rel', # 相对模式
        #         cooldown=0,           # 调整学习率后，忽略的 epochs 数
        #         min_lr=0,             # 学习率下限
        #         eps=1e-08             # 避免学习率被减少到 0
        #     ),
        #     'interval': 'epoch',     # 指定 scheduler 是按 epoch 还是按 step 调整
        #     'monitor': 'val_loss'    # 指定调整学习率时依赖的量
        # }
        return {
            'optimizer': optimizer,
            'lr_scheduler': {
                'scheduler': scheduler,
                'interval': 'step',
                'monitor': 'val_loss',
            },
        }

    def on_train_epoch_end(self):
        outputs = self.training_step_outputs
        adjust_factor = self.hparams.config_params['adjust_factor']
        alpha = self.hparams.config_params['alpha']
        correct_major_ratio = self.calculate_epoch_correct_major_ratio()
        self.dynamic_alpha = min(alpha + adjust_factor * (1 - correct_major_ratio), 1.0)

        self.log('epoch_dynamic_alpha', self.dynamic_alpha)

        both_correct_ratio = self.both_correct_count['train'] / self.total_samples['train']
        self.logger.experiment.add_scalars("both_correct_ratio",{'train': both_correct_ratio}, self.current_epoch)
        
        loss = sum(self.total_loss_epoch['train']) / len(self.total_loss_epoch['train'])
        focal_loss_major = sum(self.focal_loss_major_epoch['train']) / len(self.focal_loss_major_epoch['train'])
        focal_loss_minor_avg = sum(self.focal_loss_minor_avg_epoch['train']) / len(self.focal_loss_minor_avg_epoch['train'])

        
        self.logger.experiment.add_scalars("loss_epoch",{'train': loss}, self.current_epoch)
        self.logger.experiment.add_scalars("focal_loss_major_epoch",{'train': focal_loss_major}, self.current_epoch)
        self.logger.experiment.add_scalars("focal_loss_minor_avg_epoch",{'train': focal_loss_minor_avg}, self.current_epoch)

        self.total_loss_epoch['train'] = []
        self.focal_loss_major_epoch['train'] = []
        self.focal_loss_minor_avg_epoch['train'] = []

        self.correct_major_count = 0
        self.both_correct_count['train'] = 0
        self.metrics.reset_metrics()

    def on_validation_epoch_end(self):

        self.log_confusion_matrices()
        
        both_correct_ratio = self.both_correct_count['val'] / self.total_samples['val']
        #self.log('val_both_correct_ratio', both_correct_ratio)

        self.logger.experiment.add_scalars("both_correct_ratio",{'val': both_correct_ratio}, self.current_epoch)
        
        loss = sum(self.total_loss_epoch['val']) / len(self.total_loss_epoch['val'])
        focal_loss_major = sum(self.focal_loss_major_epoch['val']) / len(self.focal_loss_major_epoch['val'])
        focal_loss_minor_avg = sum(self.focal_loss_minor_avg_epoch['val']) / len(self.focal_loss_minor_avg_epoch['val'])
        
        self.logger.experiment.add_scalars("loss_epoch",{'val': loss}, self.current_epoch)
        self.logger.experiment.add_scalars("focal_loss_major_epoch",{'val': focal_loss_major}, self.current_epoch)
        self.logger.experiment.add_scalars("focal_loss_minor_avg_epoch",{'val': focal_loss_minor_avg}, self.current_epoch)
        
        self.total_loss_epoch['val'] = []
        self.focal_loss_major_epoch['val'] = []
        self.focal_loss_minor_avg_epoch['val'] = []


        self.both_correct_count['val'] = 0
        self.metrics.reset_metrics()

    def calculate_epoch_correct_major_ratio(self):

        if self.total_samples['train']  > 0:
            return self.correct_major_count / self.total_samples['train']
        else:
            return 0
        
    def plot_confusion_matrix(self, conf_matrix, class_names):
        conf_matrix_np = conf_matrix.cpu().numpy()


        fig, ax = plt.subplots(figsize=(10, 8))
        sns.heatmap(conf_matrix_np, annot=True, fmt='g', ax=ax, cmap='Blues', xticklabels=class_names, yticklabels=class_names)
        ax.set_xlabel('Predicted labels')
        ax.set_ylabel('True labels')
        ax.set_title('Confusion Matrix')
        plt.xticks(rotation=30, ha="right")
        plt.tight_layout()
        return fig
    
    def log_confusion_matrices(self):

        conf_matrix_major = self.metrics.conf_matrix_major.compute()
        save_dir = os.path.join(current_dir, 'confusion_matrices')
        os.makedirs(save_dir, exist_ok=True)

        major_labels = self.major_label_encoder.inverse_transform(np.arange(conf_matrix_major.shape[0]))

        major_label_map = {
            '10': '10 Vertrag, Angebot',
            '20': '20 Dokumentation Baustelle',
            '30': '30 Schriftverkehr AG',
            '40': '40 Abrechnung AG',
            '50': '50 Nachunternehmer',
            '60': '60 Lieferant',
            '70': '70 Allgemein'
        }

        major_class_names = [major_label_map[str(label)] for label in major_labels]
        fig = self.plot_confusion_matrix(conf_matrix_major, major_class_names)
        self.logger.experiment.add_figure("Major Classes Confusion Matrix", fig, self.current_epoch)
        file_path = os.path.join(save_dir, f"Major_Classes_Confusion_Matrix_Epoch_{self.current_epoch}.png")
        fig.savefig(file_path)
        plt.close(fig)

        for key, matrix in self.metrics.conf_matrix_minor.items():
            if key in self.metrics.updated_minors:
                minor_indices = list(self.minor_samples_per_class[int(key)].keys())
                minor_class_names = [self.minor_label_encoder.classes_[idx] for idx in minor_indices]
                fig = self.plot_confusion_matrix(matrix.compute(), minor_class_names)
                self.logger.experiment.add_figure(f"Minor Classes Confusion Matrix - Class {key}", fig, self.current_epoch)
                file_path = os.path.join(save_dir, f"Minor_Classes_Confusion_Matrix - Class {key}_Epoch_{self.current_epoch}.png")
                fig.savefig(file_path)
                plt.close(fig)
        

class CustomMetrics:
    def __init__(self, major_num_classes, minor_num_classes_per_major, device='cpu'):
        self.device = device
        self.metrics_major = MetricCollection({
            'accuracy_macro': Accuracy(num_classes=major_num_classes, average='macro', task='multiclass'),
            'accuracy_weighted': Accuracy(num_classes=major_num_classes, average='weighted', task='multiclass'),
            'precision_macro': Precision(num_classes=major_num_classes, average='macro', task='multiclass'),
            'precision_weighted': Precision(num_classes=major_num_classes, average='weighted', task='multiclass'),
            'recall_macro': Recall(num_classes=major_num_classes, average='macro', task='multiclass'),
            'recall_weighted': Recall(num_classes=major_num_classes, average='weighted', task='multiclass'),
            'f1_macro': F1Score(num_classes=major_num_classes, average='macro', task='multiclass'),
            'f1_weighted': F1Score(num_classes=major_num_classes, average='weighted', task='multiclass'),
            'top_k_accuracy': Accuracy(top_k=3, num_classes=major_num_classes, task='multiclass')
        }).to(device)
        self.conf_matrix_major = ConfusionMatrix(num_classes=major_num_classes, task='multiclass').to(device)
        self.metrics_minor = {}
        self.conf_matrix_minor = {}
        self.updated_minors = set()
        for major_class, num_classes in minor_num_classes_per_major.items():
            if num_classes < 2:
                continue
            self.metrics_minor[str(major_class)] = MetricCollection({
                'accuracy_macro': Accuracy(num_classes=num_classes, average='macro', task='multiclass'),
                'accuracy_weighted': Accuracy(num_classes=num_classes, average='weighted', task='multiclass'),
                'precision_macro': Precision(num_classes=num_classes, average='macro', task='multiclass'),
                'precision_weighted': Precision(num_classes=num_classes, average='weighted', task='multiclass'),
                'recall_macro': Recall(num_classes=num_classes, average='macro', task='multiclass'),
                'recall_weighted': Recall(num_classes=num_classes, average='weighted', task='multiclass'),
                'f1_macro': F1Score(num_classes=num_classes, average='macro', task='multiclass'),
                'f1_weighted': F1Score(num_classes=num_classes, average='weighted', task='multiclass'),
                'top_k_accuracy': Accuracy(top_k=min(3, num_classes), num_classes=num_classes, task='multiclass')
            }).to(device)
            self.conf_matrix_minor[str(major_class)] = ConfusionMatrix(num_classes=num_classes, task='multiclass').to(device)


    def compute_metrics(self, logits_major, major_labels, correct_major, logits_dict_minor, local_minor_labels):
        self.metrics_major.update(logits_major, major_labels)
        metrics_major = {k: v.item() for k, v in self.metrics_major.compute().items()}
        self.conf_matrix_major.update(logits_major, major_labels)
        #conf_matrix_major = self.conf_matrix_major.compute()

        metrics_minor = {}
        #conf_matrices_minor = {}
        both_correct_count = 0
        correct_idxs = correct_major.nonzero(as_tuple=True)[0]

        for idx in correct_idxs:
            major_label = str(major_labels[idx].item())
            if major_label in logits_dict_minor:
                logits_minor_all = logits_dict_minor[major_label]
                logits_minor = logits_minor_all[:, idx, :]
                local_minor_label = local_minor_labels[idx]

                pred_minor = torch.argmax(logits_minor, dim=1)
                if pred_minor.item() == local_minor_label.item():
                    both_correct_count += 1

                self.metrics_minor[major_label].update(logits_minor, local_minor_label.unsqueeze(0))
                metrics_minor[major_label] = {k: v.item() for k, v in self.metrics_minor[major_label].compute().items()}
                self.conf_matrix_minor[major_label].update(logits_minor, local_minor_label.unsqueeze(0))
                #conf_matrices_minor[major_label] = self.conf_matrix_minor[major_label].compute()
                self.updated_minors.add(major_label)
            else:  # If there's only one minor class under the major
                both_correct_count += 1
        
        if metrics_minor and self.updated_minors:
            metrics_minor_avg = self._average_metrics(metrics_minor) 
        else: 
            metrics_minor_avg = {} 

        return {
            'major': metrics_major,
            'minor': metrics_minor,
            'average_minor': metrics_minor_avg,
            #'confusion_matrix_major': conf_matrix_major,
            #'confusion_matrices_minor': conf_matrices_minor
        }, both_correct_count


    def _average_metrics(self, metrics_minor):
        keys = ['accuracy_macro', 'accuracy_weighted', 'precision_macro', 'precision_weighted', 
                'recall_macro', 'recall_weighted', 'f1_macro', 'f1_weighted', 'top_k_accuracy']
        avg = {key: 0 for key in keys}
        total_count = len(metrics_minor)

        for metrics in metrics_minor.values():
            for key in keys:
                avg[key] += metrics.get(key, 0)

        if total_count > 0:
            for key in avg:
                avg[key] /= total_count

        return avg

    def reset_metrics(self):
        self.metrics_major.reset()
        self.conf_matrix_major.reset()
        
        for major_class in self.metrics_minor:
            self.metrics_minor[major_class].reset()
            self.conf_matrix_minor[major_class].reset()


if __name__ == '__main__':

    config_params = {
        "data_dir" : Path(f'Dataset/JaegerCloud_Data_2024/Data/no_strat_all_comb_no_dom_att_info'),
        #"model_name": 'deepset/gbert-large',
        "model_name": 'bert-base-german-cased',
        "max_document_length": 1600,
        "segment_length" : 200,
        "overlap" : 50,
        "epochs" : 200,
        "batch_size": 8,
        "learning_rate": 5e-5,
        "dropout_p": {
            "major": 0.1,
            "minor": {    
                "0": 0.2,
                "1": 0.2,
                "2": 0.2,
                "3": 0,
                "4": 0.2,
                "5": 0.2,
                "6": 0.2
            },
        },
        "adjust_factor": 0.1,
        "alpha": 0.5,
        "accumulate_grad_batches" : 32,
        "feature_extraction" : False,
        "min_gamma": 0.5,
        "max_gamma": 2,
        "last_checkpoint_path": None#f'{current_dir}/checkpoints/20240422-084719/best-checkpoint.ckpt'
    }

    if torch.cuda.is_available() and torch.cuda.get_device_capability(0)[0] >= 7:  # 7 for Volta architecture or newer
        torch.set_float32_matmul_precision('medium')

    data_module = TextClassificationDataModule(config_params)
    data_module.setup()
    config_params['class_stats'] = data_module.get_class_stats()
    model = TextClassificationModel(config_params)


    precision = '16-mixed' if torch.cuda.is_available() else 32

    date_time = datetime.now().strftime('%Y%m%d-%H%M%S')
    checkpoint_dir = Path(current_dir) / 'checkpoints' / date_time
    checkpoint_dir.mkdir(parents=True, exist_ok=True)

    checkpoint_callback = ModelCheckpoint(
                                monitor='val_loss',  
                                dirpath=checkpoint_dir,
                                filename='best-checkpoint',
                                save_top_k=1,
                                verbose=True,
                                mode='min'
                            )
    
    early_stop_callback = EarlyStopping(
                                        monitor='val_loss',
                                        min_delta=0.0001, 
                                        patience=10,
                                        strict=False,
                                        verbose=True,
                                        mode='min'
                                        )


    trainer = pl.Trainer(
        accelerator='auto',
        devices=1,
        max_epochs=config_params['epochs'],
        #gradient_clip_val=0.5,
        callbacks=[
                   checkpoint_callback, 
                   early_stop_callback, 
                   LearningRateMonitor()],
        logger=TensorBoardLogger(f"{current_dir}/tb_logs/{date_time}", log_graph=True),
        precision=precision,
        accumulate_grad_batches=config_params['accumulate_grad_batches'],
        gradient_clip_val=1, 
    )

    

    find_learning_rate = False
    if find_learning_rate:

        tuner = Tuner(trainer)
        #tuner.scale_batch_size(model, mode="power")

        lr_finder = tuner.lr_find(model, data_module)
        #scale_batch_size = tuner.scale_batch_size(model,data_module, mode="power")

        #print('scale_batch_size:',scale_batch_size)
        # # 打印学习率建议
        print(f"Suggested Learning Rate: {lr_finder.suggestion()}")

        # # 绘制学习率图像，并显示建议的学习率
        # fig = lr_finder.plot(suggest=True)
        # fig.show()

        # # 打印lr_finder的结果
        # print(lr_finder.results)
    else:
        trainer.fit(model, data_module, ckpt_path=config_params['last_checkpoint_path'])
