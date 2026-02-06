import optuna
from optuna.integration import PyTorchLightningPruningCallback
from pytorch_lightning.callbacks import EarlyStopping, ModelCheckpoint, LearningRateMonitor
from pathlib import Path
import sys

current_script_path = Path(__file__).resolve()
current_dir = current_script_path.parent

sys.path.append(current_dir)


#from config import *
from prepare_data import *
from train_pl import *

def objective(trial: optuna.trial.Trial):


    config_params = {
        "data_dir" : Path(f'Dataset/JaegerCloud_Data_2024/Data/no_strat_all_comb_no_dom_att_info'),
        "model_name": "bert-base-german-cased",
        "max_document_length": 1600,
        "segment_length" : 200,#trial.suggest_categorical('segment_length', [100, 150, 200, 250, 300]),
        "overlap" : 50,#trial.suggest_categorical('overlap', [10, 20, 30, 40, 50, 60, 70, 80]),
        "epochs" : 50,
        "batch_size": 4,
        "learning_rate": trial.suggest_loguniform('learning_rate', 1e-6, 3e-5),

        "dropout_p": {
            "major": trial.suggest_float('dropout_p_major', 0.1, 0.5),
            "minor": {    
                "0": trial.suggest_float('dropout_p_0', 0.1, 0.5),
                "1": trial.suggest_float('dropout_p_1', 0.1, 0.5),
                "2": trial.suggest_float('dropout_p_2', 0.1, 0.5),
                "3": trial.suggest_float('dropout_p_3', 0.1, 0.5),
                "4": trial.suggest_float('dropout_p_4', 0.1, 0.5),
                "5": trial.suggest_float('dropout_p_5', 0.1, 0.5),
                "6": trial.suggest_float('dropout_p_6', 0.1, 0.5),
            },
        },
        "adjust_factor": 1,#trial.suggest_float('adjust_factor', 1, 8),
        "alpha": 0.1,#trial.suggest_float('alpha', 0.1, 0.9),
        "accumulate_grad_batches" : trial.suggest_categorical('accumulate_grad_batches', [16, 32, 64, 128]),
        "feature_extraction" : False,
        "min_gamma": 0.5,#trial.suggest_float('min_gamma', 0.5, 1.0),
        "max_gamma": 2.0#trial.suggest_float('max_gamma', 1.0, 2.0),


    }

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
                                        patience=5,
                                        strict=False,
                                        verbose=True,
                                        mode='min'
                                        )

    trainer = pl.Trainer(
        accelerator='auto',
        devices=1,
        max_epochs=config_params['epochs'],  
        val_check_interval=1.0,
        callbacks=[
            checkpoint_callback,
            early_stop_callback,
            LearningRateMonitor()
            #PyTorchLightningPruningCallback(trial, monitor="val_loss")
        ],
        logger=TensorBoardLogger(f"{current_dir}/tb_logs/{date_time}", log_graph=True),
        precision=precision,
        accumulate_grad_batches=config_params['accumulate_grad_batches']
    )
    
    trainer.fit(model, data_module)

    return trainer.callback_metrics["val_loss"].item()


if __name__ == '__main__':
    if torch.cuda.is_available() and torch.cuda.get_device_capability(0)[0] >= 7:  # 7 for Volta architecture or newer
        torch.set_float32_matmul_precision('high')
    date_time = datetime.now().strftime('%Y%m%d-%H%M%S')
    database_path = f'{current_dir}/HY_search_logs/{date_time}'
    if not os.path.exists(database_path):
        os.makedirs(database_path)  # 如果目录不存在，创建目录
    storage_url = f"sqlite:///{database_path}/db.sqlite3"
    study_name = f"Final Test {date_time}"

    #optuna.delete_study(study_name=study_name, storage=storage_url)

    study = optuna.create_study(
                    storage=storage_url,
                    study_name=study_name,
                    direction='minimize'
                    )

    study.optimize(objective, n_trials=20)  

    print("Best trial:")
    trial = study.best_trial
    print(f"  Value: {trial.value}")
    print("  Params: ")
    for key, value in trial.params.items():
        print(f"    {key}: {value}")
    fig = optuna.visualization.plot_param_importances(study)
    fig.write_image(f'{current_dir}/HY_search_logs/plot_param_importances.png')
    fig =optuna.visualization.plot_optimization_history(study)
    fig.write_image(f'{current_dir}/HY_search_logs/plot_optimization_history.png')
    fig =optuna.visualization.plot_slice(study, params=['segment_length', 'overlap', 'learning_rate','dropout_p','accumulate_grad_batches'])
    fig.write_image(f'{current_dir}/HY_search_logs/plot_slice.png')
