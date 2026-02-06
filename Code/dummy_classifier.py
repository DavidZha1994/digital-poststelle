# -*- coding: utf-8 -*-
# Author: Yu Zha, Machine Learning Researcher at Jaeger Gruppe
# License: MIT
#
# Copyright (c) 2024 Jaeger Gruppe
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
 
import random
import torch
import numpy as np


def generate_dummy_classification_result(email_text=None, email_metadata=None):

    major_labels_distribution = [
        {"label": "30 Schriftverkehr AG", "weight": 16907, "score_range": (0.75, 0.95)},
        {"label": "20 Dokumentation Baustelle", "weight": 4162, "score_range": (0.70, 0.90)},
        {"label": "60 Lieferant", "weight": 3519, "score_range": (0.65, 0.85)},
        {"label": "50 Nachunternehmer", "weight": 3252, "score_range": (0.60, 0.80)},
        {"label": "10 Vertrag, Angebot", "weight": 1878, "score_range": (0.55, 0.75)},
        {"label": "40 Abrechnung AG", "weight": 1732, "score_range": (0.50, 0.70)},
        {"label": "70 Allgemein", "weight": 1587, "score_range": (0.45, 0.65)}
    ]
    
    minor_labels_distribution = {
        "30 Schriftverkehr AG": [
            {"original_label": "30-10 Schriftverkehr AG Eingang", "weight": 12933, "score_range": (0.75, 0.95)},
            {"original_label": "30-20 Schriftverkehr AG Ausgang", "weight": 2917, "score_range": (0.65, 0.85)},
            {"original_label": "30-XX kein Wert (nicht mehr verfügbar)", "weight": 1057, "score_range": (0.55, 0.75)}
        ],
        "20 Dokumentation Baustelle": [
            {"original_label": "20-30 Protokolle, Terminpläne", "weight": 1430, "score_range": (0.75, 0.95)},
            {"original_label": "20-50 Behinderung, Mängel", "weight": 836, "score_range": (0.70, 0.90)},
            {"original_label": "20-XX kein Wert (nicht mehr verfügbar)", "weight": 437, "score_range": (0.65, 0.85)},
            {"original_label": "20-40 Bilder", "weight": 408, "score_range": (0.60, 0.80)},
            {"original_label": "20-20 Pläne, Türlisten (nicht mehr verfügbar)", "weight": 365, "score_range": (0.55, 0.75)},
            {"original_label": "20-10 Arbeitsvorbereitung", "weight": 320, "score_range": (0.50, 0.70)},
            {"original_label": "20-60 Prüfzeugnisse, Nachweise", "weight": 190, "score_range": (0.45, 0.65)},
            {"original_label": "20-90 Sonstiges", "weight": 176, "score_range": (0.40, 0.60)}
        ],
        "60 Lieferant": [
            {"original_label": "60-30 Bestellungen", "weight": 1701, "score_range": (0.75, 0.95)},
            {"original_label": "60-80 Schriftverkehr", "weight": 844, "score_range": (0.65, 0.85)},
            {"original_label": "60-20 Anfragen, Angebote", "weight": 744, "score_range": (0.55, 0.75)},
            {"original_label": "60-XX kein Wert (nicht mehr verfügbar)", "weight": 230, "score_range": (0.45, 0.65)}
        ],
        "50 Nachunternehmer": [
            {"original_label": "50-80 Schriftverkehr", "weight": 2443, "score_range": (0.75, 0.95)},
            {"original_label": "50-10 Vertrag", "weight": 279, "score_range": (0.65, 0.85)},
            {"original_label": "50-50 Anfragen, Angebote", "weight": 231, "score_range": (0.55, 0.75)},
            {"original_label": "50-XX kein Wert (nicht mehr verfügbar)", "weight": 193, "score_range": (0.45, 0.65)},
            {"original_label": "50-90 Sonstiges", "weight": 106, "score_range": (0.35, 0.55)}
        ],
        "10 Vertrag, Angebot": [
            {"original_label": "10-10 Angebotsunterlagen", "weight": 1153, "score_range": (0.75, 0.95)},
            {"original_label": "10-20 Vertrag, Bürgschaften, Versicherung", "weight": 367, "score_range": (0.65, 0.85)},
            {"original_label": "10-30 Leistungsverzeichnis, Nachträge", "weight": 141, "score_range": (0.55, 0.75)},
            {"original_label": "10-40 Abnahme, Gewährleistung", "weight": 121, "score_range": (0.45, 0.65)},
            {"original_label": "10-XX kein Wert (nicht mehr verfügbar)", "weight": 96, "score_range": (0.35, 0.55)}
        ],
        "40 Abrechnung AG": [
            {"original_label": "40-30 Abrechnung AG Abrechnungsunterlagen", "weight": 1732, "score_range": (0.75, 0.95)}
        ],
        "70 Allgemein": [
            {"original_label": "70-20 Intern", "weight": 669, "score_range": (0.75, 0.95)},
            {"original_label": "70-30 Schriftverkehr Allgemein", "weight": 391, "score_range": (0.65, 0.85)},
            {"original_label": "70-10 Rechtsanwalt/ Gutachter", "weight": 271, "score_range": (0.55, 0.75)},
            {"original_label": "70-30 Schriftverkehr (Gesprächsnotiz)", "weight": 98, "score_range": (0.45, 0.65)},
            {"original_label": "70-XX kein Wert (nicht mehr verfügbar)", "weight": 85, "score_range": (0.35, 0.55)},
            {"original_label": "70-40 Schriftverkeher Allgemein", "weight": 73, "score_range": (0.25, 0.45)}
        ]
    }
    
    total_weight = sum(item["weight"] for item in major_labels_distribution)
    major_labels = []
    
    for item in major_labels_distribution:
        min_score, max_score = item["score_range"]
        score = round(random.uniform(min_score, max_score), 2)
        major_labels.append({
            "label": item["label"],
            "score": score
        })
    
    major_labels.sort(key=lambda x: x["score"], reverse=True)
    
    minor_labels = {}
    for major_label in major_labels_distribution:
        major_name = major_label["label"]
        if major_name in minor_labels_distribution:
            minor_labels_list = []
            for minor_item in minor_labels_distribution[major_name]:
                min_score, max_score = minor_item["score_range"]
                score = round(random.uniform(min_score, max_score), 2)
                minor_labels_list.append({
                    "original_label": minor_item["original_label"],
                    "score": score
                })
            
            minor_labels_list.sort(key=lambda x: x["score"], reverse=True)
            minor_labels[major_name] = minor_labels_list
    
    result = {
        "preprocess_time": 0.1,
        "inference_time": 0.2, 
        "full_text": email_text if email_text else "Dummy email text",
        "major_labels": major_labels,
        "minor_labels": minor_labels
    }
    
    return result


def is_model_available():

    if torch.cuda.is_available():
        return True
    
    if hasattr(torch, 'backends') and hasattr(torch.backends, 'mps') and torch.backends.mps.is_available():
        return True

    return False