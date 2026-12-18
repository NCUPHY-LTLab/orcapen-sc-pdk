---
title: "文件與網站"
sidebar: development
---

使用鎖定的文件環境建置網站；流程不會執行筆記本或啟動求解器。

## 本機建置

請先產生 README 與圖層片段；Quarto 會在執行 pre-render hook 前掃描這些納入的檔案。同一步驟也會把 `pyproject.toml` 的套件版本寫入 `docs/_variables.yml`、版本選單與文件徽章。頁面中的目前版本一律寫成 `{{{< var version >}}}`，不要直接寫數字。

```bash
uv sync -p 3.12 --locked --group docs
uv run --group docs python scripts/sync_qmd_notebooks.py notebooks/src notebooks
uv run --group docs python scripts/build_overview_snippets.py
uv run --group docs quarto render docs --no-execute
uv run python scripts/check_docs_navigation.py docs/_site
```

筆記本同步命令應回報沒有差異。網站輸出位於 `docs/_site/`。本機靜態預覽可用下列命令在本機迴路介面提供已建置網站：

```bash
python -m http.server --directory docs/_site 8000 --bind 127.0.0.1
```

發布後請執行 `uv run python scripts/check_pinned_links.py`。它會請求 `README.md` 與 `docs/` 中所有指向 tag、commit 或帶版本文件網站的連結，任何一個不是 200 就以非零狀態結束。連結中的 `{{{< var version >}}}` 會以 `pyproject.toml` 的版本代入。它不屬於 PR 的 CI。本儲存庫自己的 tag 尚未建立時，加上 `--skip-current-version`，這些連結會另外列出。

## 編輯筆記本指南

正式教學來源位於 `notebooks/src/`，供下載的筆記本位於 `notebooks/`。只有在配對筆記本需要更新時，才使用同步工具明確指定 `--generate`。修改可執行範例前，請確認相符的 SCGSim 版本與使用說明。

## 網站頁面與發布

可審閱的拉取請求會建置網站供審閱；`main` 分支成功建置後會發布至 [GitHub Pages](https://ncuphy-ltlab.github.io/orcapen-sc-pdk/)。網站使用 Quarto 原生導覽與 Askr 主題，詳見[主題與工具鏈](features/docs-theme.md)。

保留舊主題網址以支援既有引用，但不將它們加回參考資料的核心路徑。

::: {.callout-note title="舊主題網址" collapse="true"}
- [CPW 諧振器參考資料](papers/cpw-resonator-references.md)
- [Transmon 參考設計](papers/transmon-reference-designs.md)
- [覆晶與 3D 整合](papers/flip-chip-3d-integration.md)
:::

## 保存已發布文件 {#preserve-released-documentation}

`docs/releases-history.json` 列出各舊版本的 `docs-site.tar.gz`，以及版本、標籤和該次 `SHA256SUMS` 記錄的 SHA-256。Pages 只下載清單指定的封存檔，並保存在 `vVERSION/`；Askr 版本選單會列出實際存在的文件版本。每次準備發布時加入上一版的一筆（見[發布流程第 2 步](releasing.md#prepare-develop)）。
