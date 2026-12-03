# twitter-text 官方測試資料

取自 [twitter/twitter-text](https://github.com/twitter/twitter-text) 的 `conformance/`
（commit `30e2430d90cf`），授權為 Apache License 2.0，全文見同資料夾的 `LICENSE`。

- `extract_urls.json`：`extract.yml` 裡跟網址有關的四組（`urls`、`urls_with_indices`、
  `urls_with_directional_markers`、`tco_urls_with_params`），內容不變，只是從 YAML 轉成 JSON。
- `weighted_length.json`：`validate.yml` 裡三組長度計算的案例，每筆只留 `description`、`text`
  和期望的 `weightedLength`。

`tlds.yml`（每個頂級網域一筆「https://twitter.<tld> 應該被認成網址」）沒有另外存檔，
測試時直接用 `x_tlds.py` 的清單產生同樣的案例。

由 `test_x_conformance.py` 使用。
