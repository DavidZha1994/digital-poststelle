
def transform_classification_result(classification_result):

    if not classification_result or 'major_labels' not in classification_result:
        return classification_result

    new_major_label = {
        "label": "00 Baustellendeckblatt",
        "score": -10.0
    }
    
    classification_result['major_labels'].append(new_major_label)
    
    if 'minor_labels' in classification_result:
        minor_labels = classification_result['minor_labels']

        removed_labels = {
            "30 Schriftverkehr AG": ["30-XX"],
            "20 Dokumentation Baustelle": ["20-XX", "20-20"],
            "60 Lieferant": ["60-XX"],
            "50 Nachunternehmer": ["50-XX"],
            "10 Vertrag, Angebot": ["10-XX"],
            "70 Allgemein": ["70-XX"]
        }
        
        for major_category, labels in removed_labels.items():
            if major_category in minor_labels:
                for label_prefix in labels:
                    for item in minor_labels[major_category]:
                        if item['original_label'].startswith(label_prefix):
                            item['original_label'] = f"{item['original_label']} (nicht mehr verfügbar)"
        
        new_minor_labels = {
            "20 Dokumentation Baustelle": [
                {"original_label": "20-20-80 Werk und Montageplanung", "score": -10.0},
                {"original_label": "20-20-90 Türlisten", "score": -10.0},
                {"original_label": "20-70 Bautagebuch", "score": -10.0},
                {"original_label": "20-80 Notizen", "score": -10.0}
            ],
            "60 Lieferant": [
                {"original_label": "60-10 Allgemeines, Auswertungen", "score": -10.0},
                {"original_label": "60-30-10 Auftragsbestätigung", "score": -10.0},
                {"original_label": "60-40-10 Anlagen, Abweichungsbescheid", "score": -10.0},
                {"original_label": "60-40-20 Lieferschein", "score": -10.0},
                {"original_label": "60-40-21 Dokumentation Zulieferer", "score": -10.0},
                {"original_label": "60-40-22 Projekt-zugeordnete Lieferscheine", "score": -10.0},
                {"original_label": "60-40-23 nicht zugeordnete Lieferscheine", "score": -10.0},
                {"original_label": "60-40-30 Rechnungsänderungsanzeige", "score": -10.0},
                {"original_label": "60-50 Bestellformular", "score": -10.0},
                {"original_label": "60-90 Sonstiges", "score": -10.0}
            ],
            "50 Nachunternehmer": [
                {"original_label": "50-20 Rechnung, Zahlungsanweisung", "score": -10.0},
                {"original_label": "50-20-10 Anlagen, Abweichungsbescheid", "score": -10.0},
                {"original_label": "50-30 Bürgschaften (NU)", "score": -10.0},
                {"original_label": "50-40 Anlagen Nachunternehmerverträge", "score": -10.0}
            ],
            "10 Vertrag, Angebot": [
                {"original_label": "10-20-10 Vertrag", "score": -10.0},
                {"original_label": "10-20-20 Bürgschaften", "score": -10.0}
            ],
            "40 Abrechnung AG": [
                {"original_label": "40-20 Abrechnung AG Mahnung", "score": -10.0},
            ]
        }
        
        for major_category, new_labels in new_minor_labels.items():
            if major_category in minor_labels:
                minor_labels[major_category].extend(new_labels)
            else:
                minor_labels[major_category] = new_labels
    
    return classification_result