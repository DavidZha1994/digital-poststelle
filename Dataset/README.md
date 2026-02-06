# Digital Poststelle - Dataset

## Introduction

### English
This directory contains tools and data for training and testing the Digital Poststelle email classification models. The dataset tools help with data preparation, cleaning, and transformation to ensure optimal model performance.

### Deutsch
Dieses Verzeichnis enthält Tools und Daten für das Training und Testen der Digitale Poststelle E-Mail-Klassifizierungsmodelle. Die Dataset-Tools unterstützen bei der Datenvorbereitung, -bereinigung und -transformation, um eine optimale Modellleistung zu gewährleisten.

## Installation

### English

#### Environment Setup
We recommend using the same Conda environment as set up for the Code directory:

1. **Install Conda** (if not already installed):
   - Download and install Miniconda or Anaconda from [https://docs.conda.io/en/latest/miniconda.html](https://docs.conda.io/en/latest/miniconda.html)

2. **Use the Code Environment**:
   ```
   conda activate digital-poststelle
   ```
   Note: If you haven't created the environment yet, please refer to the [Code README](/Code/README.md) for instructions.

3. **Install Additional Dependencies** (if needed):
   ```
   pip install -r requirements.txt
   ```
   Note: This step is only necessary if there are dataset-specific dependencies not included in the main environment.

### Deutsch

#### Umgebungseinrichtung
Wir empfehlen die Verwendung derselben Conda-Umgebung, die für das Code-Verzeichnis eingerichtet wurde:

1. **Conda installieren** (falls noch nicht installiert):
   - Laden Sie Miniconda oder Anaconda von [https://docs.conda.io/en/latest/miniconda.html](https://docs.conda.io/en/latest/miniconda.html) herunter und installieren Sie es

2. **Code-Umgebung verwenden**:
   ```
   conda activate digital-poststelle
   ```
   Hinweis: Wenn Sie die Umgebung noch nicht erstellt haben, lesen Sie bitte die [Code README](/Code/README.md) für Anweisungen.

3. **Zusätzliche Abhängigkeiten installieren** (falls erforderlich):
   ```
   pip install -r requirements.txt
   ```
   Hinweis: Dieser Schritt ist nur notwendig, wenn es Dataset-spezifische Abhängigkeiten gibt, die nicht in der Hauptumgebung enthalten sind.

## Usage

### English

#### Data Preparation
The dataset tools include several utilities for data preparation:

1. **Cleaning Email Data**:
   ```
   python clean_msg.py
   ```

2. **Converting JSON to CSV**:
   ```
   python json2csv.py
   ```

3. **Data Matching and Processing**:
   ```
   python matching_new.py
   ```

#### Jupyter Notebooks
The repository includes several Jupyter notebooks for data exploration and analysis:

- `Toolbox.ipynb`: General utilities for data manipulation
- `data_check.ipynb`: Tools for validating dataset integrity
- `extension.ipynb`: Extensions for additional data processing

To run a notebook:
```
jupyter notebook [notebook_name].ipynb
```

### Deutsch

#### Datenvorbereitung
Die Dataset-Tools umfassen mehrere Hilfsprogramme für die Datenvorbereitung:

1. **E-Mail-Daten bereinigen**:
   ```
   python clean_msg.py
   ```

2. **JSON in CSV konvertieren**:
   ```
   python json2csv.py
   ```

3. **Datenabgleich und -verarbeitung**:
   ```
   python matching_new.py
   ```

#### Jupyter Notebooks
Das Repository enthält mehrere Jupyter-Notebooks für Datenexploration und -analyse:

- `Toolbox.ipynb`: Allgemeine Hilfsprogramme für die Datenmanipulation
- `data_check.ipynb`: Tools zur Überprüfung der Datenintegrität
- `extension.ipynb`: Erweiterungen für zusätzliche Datenverarbeitung

Um ein Notebook auszuführen:
```
jupyter notebook [notebook_name].ipynb
```

## Support

### English
For technical support or questions, please contact your system administrator or IT support team.

### Deutsch
Für technischen Support oder Fragen wenden Sie sich bitte an Ihren Systemadministrator oder IT-Support.

## License

### English
This software is proprietary and confidential. Unauthorized copying or distribution is prohibited.

### Deutsch
Diese Software ist proprietär und vertraulich. Unautorisiertes Kopieren oder Verteilen ist untersagt.