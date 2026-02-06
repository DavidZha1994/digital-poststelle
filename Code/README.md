# Digital Poststelle - Code

## Introduction

### English
This directory contains the machine learning models and backend services for the Digital Poststelle email classification system. The code implements automated email processing, classification algorithms, and integration with the Outlook Add-in.

### Deutsch
Dieses Verzeichnis enthält die maschinellen Lernmodelle und Backend-Dienste für das Digitale Poststelle E-Mail-Klassifizierungssystem. Der Code implementiert automatisierte E-Mail-Verarbeitung, Klassifizierungsalgorithmen und Integration mit dem Outlook-Add-in.

## Installation

### English

#### Environment Setup
We recommend using Conda for environment management to ensure compatibility and proper version control:

1. **Install Conda**:
   - Download and install Miniconda or Anaconda from [https://docs.conda.io/en/latest/miniconda.html](https://docs.conda.io/en/latest/miniconda.html)

2. **Create a Conda Environment**:
   ```
   conda env create -f environment.yaml
   ```

3. **Activate the Environment**:
   ```
   conda activate digital-poststelle
   ```

4. **Install Additional Dependencies**:
   ```
   pip install -r requirements.txt
   ```
   Note: If requirements.txt is not available, the necessary packages are specified in the environment.yaml file.

### Deutsch

#### Umgebungseinrichtung
Wir empfehlen die Verwendung von Conda für die Umgebungsverwaltung, um Kompatibilität und ordnungsgemäße Versionskontrolle zu gewährleisten:

1. **Conda installieren**:
   - Laden Sie Miniconda oder Anaconda von [https://docs.conda.io/en/latest/miniconda.html](https://docs.conda.io/en/latest/miniconda.html) herunter und installieren Sie es

2. **Conda-Umgebung erstellen**:
   ```
   conda env create -f environment.yaml
   ```

3. **Umgebung aktivieren**:
   ```
   conda activate digital-poststelle
   ```

4. **Zusätzliche Abhängigkeiten installieren**:
   ```
   pip install -r requirements.txt
   ```
   Hinweis: Wenn requirements.txt nicht verfügbar ist, sind die erforderlichen Pakete in der environment.yaml-Datei angegeben.

## Configuration

### English
The system configuration is managed through the `config.yaml` file. You can adjust the following settings:

- Model parameters
- API endpoints
- Classification thresholds
- Cache settings

### Deutsch
Die Systemkonfiguration wird über die Datei `config.yaml` verwaltet. Sie können die folgenden Einstellungen anpassen:

- Modellparameter
- API-Endpunkte
- Klassifizierungsschwellenwerte
- Cache-Einstellungen

## Usage

### English

#### Training the Model
To train the classification model:
```
python train_pl.py
```

#### Running the API Server
To start the development API server:
```
python dp_api_new.py -env dev
```
To start the productive API server:
```
python dp_api_new.py -env prod
```


### Deutsch

#### Training des Modells
Um das Klassifizierungsmodell zu trainieren:
```
python train_pl.py
```

#### Starten des API-Servers
Um den dev API-Server zu starten:
```
python dp_api_new.py -env dev
```
Um den prod API-Server zu starten:
```
python dp_api_new.py -env prod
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