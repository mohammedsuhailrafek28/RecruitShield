# EMSCAD baselines

Dataset SHA-256: `59253295129d8b6a27607f9904f7d4ddf4dbb0ee35e079c7eb51b58b5e62bf60`  
Selection: validation PR-AUC; threshold = max F1 on validation. Test split not used for selection.

| model | split | precision | recall | F1 | PR-AUC | ROC-AUC | FPR | TN | FP | FN | TP |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A_tfidf_logreg | validation | 0.7179 | 0.7 | 0.7089 | 0.681 | 0.9484 | 0.0129 | 2520 | 33 | 36 | 84 |
| A_tfidf_logreg | test | 0.7912 | 0.6 | 0.6825 | 0.6796 | 0.8162 | 0.0074 | 2534 | 19 | 48 | 72 |
| B_word_char_tfidf_calibrated_linear_svm | validation | 0.7167 | 0.7167 | 0.7167 | 0.7241 | 0.9489 | 0.0133 | 2519 | 34 | 34 | 86 |
| B_word_char_tfidf_calibrated_linear_svm | test | 0.6116 | 0.6167 | 0.6141 | 0.6541 | 0.7907 | 0.0184 | 2506 | 47 | 46 | 74 |

Deployed to backend: **B_word_char_tfidf_calibrated_linear_svm** (highest validation PR-AUC).
