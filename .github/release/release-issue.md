## 目標

發行 OrcaPen SC PDK {{VERSION}}，讓使用者拿到自 {{PREVIOUS}} 以來合併進 `develop` 的變更。

## 範圍

版本 {{VERSION}}（{{升哪一位：PATCH、MINOR 或 MAJOR}}）。決定版本的標籤：{{產生的清單中最高一組的標籤，例如 `documentation`；清單只有一組時，就是那一組的標籤}}。自 `v{{PREVIOUS}}` 以來合併的 PR：

- {{每個 PR 一行：#編號 標題（它的 Issue #編號），標籤 `標籤`；沒有標籤的寫「無標籤」}}

{{PATCH 寫「PATCH 不需要審查架構項 #147（只有 MINOR、MAJOR 需要）。」；MINOR 或 MAJOR 寫 #147 審查結果留言的連結}}

## 不得改變

{{PATCH 與 MINOR 寫「同樣的參數畫出同樣的版圖。」，再寫明本次有沒有 cell、版圖或公開 API 的變更；MAJOR 寫明哪些版圖會改變，以及其餘不變的部分}}

## 驗收

- [ ] 準備 PR 合併進 `develop`（第 2 步）
- [ ] 推進 PR 合併進 `main`（第 3、4 步）
- [ ] 標籤 `v{{VERSION}}` 推送，Prepare release 成功（第 5、6 步）
- [ ] GitHub Release 發布，四個檔案齊全（第 7 步）
- [ ] 第 8 步的檢查通過，`develop` 已與 `main` 比對（第 8、9 步）

## 待 I-LI 決定

{{要 I-LI 決定的事，每項一行；沒有就寫「無。」}}
