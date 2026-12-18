---
title: "發布流程"
sidebar: development
---

合併進 `develop` 的每項變更，都會隨一個有版號的版本交到使用者手上。下一版的版號依 [Semantic Versioning](https://semver.org/)，由已合併 PR 的 label 決定。一次發布會把 `develop` 推進 `main`、在 `main` 打標籤，並把套件與文件發布成 GitHub Release。每一步都由本儲存庫的 Architecture Lead（維護本儲存庫的代理工作階段）執行，見[誰執行發布](#who-runs-releases)。

## 版號

| 升版 | 時機 | 例子 |
| --- | --- | --- |
| MAJOR | 使用者必須修改程式、版圖或環境才能繼續使用。 | 移除或改名 cell、變更圖層、拒絕原本接受的輸入、相依套件的不相容更新。 |
| MINOR | 新增內容，原本的用法不受影響。 | 新增 cell、功能或資料。 |
| PATCH | 修正與文件。 | 修正一個 cell、修正一頁文件。 |

## Label

開 PR 的人為它標上一個影響 label：`breaking`（MAJOR）、`enhancement`（MINOR），或 `bug`、`documentation`（PATCH）。上一個 `vX.Y.Z` 標籤之後合併的 PR 中，最高的 label 決定這次升哪一位。[`.github/release.yml`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/main/.github/release.yml) 依這些 label 為 GitHub 產生的發布說明分組；沒有 label 的 PR 會列在「Other changes」。

## 何時發布

`develop` 在上次發布後有新的合併、而且檢查都通過時，就準備下一版。同一段時間合併的相關 PR 可以合成一版。本頁的命令使用兩個 shell 變數：`PREVIOUS` 是最新的套件版本（`gh release list` 會列出），`VERSION` 是這次要發布的版本。

```bash
PREVIOUS=2.0.0   # 最新的套件版本
git fetch origin --tags
git log --oneline --first-parent "v$PREVIOUS"..origin/develop
gh run list --branch develop --event push --commit "$(git rev-parse origin/develop)"
```

`git log` 列出上次發布後的合併。`gh run list` 會列出 PDK package checks、Simulation layout checks 與 Tutorial preparation，三者都必須是 `success`。

## 發布步驟

### 1. 開發布 Issue

先預覽 GitHub 產生的發布說明；清單中最高的分組決定 `VERSION`。

```bash
gh api repos/NCUPHY-LTLab/orcapen-sc-pdk/releases/generate-notes \
  -f tag_name=next -f target_commitish=develop \
  -f previous_tag_name="v$PREVIOUS" --jq .body
VERSION=3.0.0    # 這次要發布的版本
gh issue create --title "OrcaPen SC PDK $VERSION" --body-file release-issue.md
```

Issue 寫明版本、決定版號的 label，以及這一版包含的 PR。第 2 步與第 3 步的 PR 都連到這個 Issue。

### 2. 準備 `develop`

從 `release/<issue>-prepare-$VERSION` 開一個 PR 進 `develop`，標上 `documentation`。它修改：

- **版本。** `pyproject.toml` 的 `version`、`orcapen_sc_pdk/__init__.py` 的 `__version__`（套件檢查要求兩者一致），以及 `docs/usage/index.md` 中說明發行版本的句子。接著執行 `uv lock`，它應該只回報 `Updated orcapen-sc-pdk v$PREVIOUS -> v$VERSION`。
- **版本頁。** `docs/home/versions.md` 與 `docs/zh-TW/home/versions.md` 把新版本列為目前版本。上一版那一列連到它的 Release 與封存版文件：英文版 `https://ncuphy-ltlab.github.io/orcapen-sc-pdk/v$PREVIOUS/en/`，中文版 `/v$PREVIOUS/`。
- **安裝命令與固定連結。** 下列搜尋會列出它們，逐一改為 `v$VERSION`。它只搜尋納入版本控制的檔案，並略過歷史清單，因為清單中的每一筆都保留自己的標籤。

  ```bash
  git grep -nF "v$PREVIOUS" -- README.md docs ':!docs/releases-history.json'
  ```

  README 中標記的安裝區塊也會帶進「概覽」與「入門」。
- **版本選單與徽章。** `docs/askr-versions.json` 只保留一筆 `{"label": "<VERSION>", "root": "/", "latest": true}`；部署時建置流程會把較早的版本加入選單。`docs/assets/badges/docs.svg` 顯示新版本。
- **較早的文件。** 依[文件與網站](docs-publishing.md)的說明，把上一版的 `docs-site.tar.gz` 加入 `docs/releases-history.json`，填入 `version`、`tag`、`asset`，以及 `gh release download "v$PREVIOUS" --pattern SHA256SUMS --output - | grep docs-site.tar.gz` 印出的 SHA-256。
- **MAJOR 版本**另在版本頁加上「從 N.x 升級」一節（錨點 `#upgrading-from-Nx`），列出每項破壞性變更與使用者要改的地方，並由「入門」、「概覽」與 README 連過去。
- **發布說明草稿**寫在 PR 內文：安裝命令、重點、MAJOR 版本的升級摘要，以及附檔。

CI 與審查都通過，且上述搜尋只剩兩個版本頁中上一版的那一列時，再合併。

### 3. 開推進 PR

```bash
gh pr create --base main --head develop \
  --title "Promote develop to main: OrcaPen SC PDK $VERSION" --body-file promotion.md
```

使用 PR 範本。在 `Issue:` 那一行連到發布 Issue，並寫 `Refs #N` 而不是 `Closes #N`，讓 Issue 保持開啟到第 8 步。內文寫明：

- **版本與目的**：版本、升哪一位，以及原因。
- **支援的使用者**：誰會使用這一版，以及如何安裝。
- **相容性與遷移**：破壞性變更與升級說明；沒有就寫「無」。
- **驗證**：合併後內容的 CI，以及其他檢查。
- **限制**：這一版不涵蓋的範圍，以及已知的未解問題。
- **隱私檢查**：差異與內文不含私人名稱、路徑、主機或資料。

### 4. 合併

```bash
gh pr checks <promotion-pr>
gh pr merge <promotion-pr> --merge
```

CI（`orcapen-ci`）與 `cross-review-gate` 都通過後才合併。請用合併提交：squash 或 rebase 會在 `main` 上留下 `develop` 沒有的提交，之後的推進就會衝突。

### 5. 等待 Pages 部署

```bash
git fetch origin
PAGES_RUN=$(gh run list --workflow pages.yml --branch main \
  --commit "$(git rev-parse origin/main)" --json databaseId --jq '.[0].databaseId // empty')
test -n "$PAGES_RUN" && gh run watch "$PAGES_RUN" --exit-status
```

等待結束時必須是 `success`；沒有它，發布工作流程會拒絕標籤。若 `PAGES_RUN` 是空的，表示執行還沒開始，過幾秒再列一次。

### 6. 在 `main` 打標籤

在 `main` HEAD 打輕量標籤，與先前的版本相同（`git cat-file -t "v$PREVIOUS"` 印出 `commit`）：

```bash
git tag "v$VERSION" origin/main
git push origin "v$VERSION"
RUN=$(gh run list --workflow release.yml --branch "v$VERSION" --json databaseId --jq '.[0].databaseId // empty')
test -n "$RUN" && gh run watch "$RUN" --exit-status
```

推送後會啟動 **Prepare release**（`.github/workflows/release.yml`）。它檢查標籤等於 `pyproject.toml` 的版本、標籤所在的提交就是 `main` HEAD，且該提交有一次成功的 `main` Pages 執行。接著它把那次執行的網站封裝成 `docs-site.tar.gz`、建置 wheel 與 sdist、寫出 `SHA256SUMS`，並把這四個檔案上傳為 `release-candidate-v$VERSION` 產物。產物要到等待結束且為 `success` 時才存在，之後再進行第 7 步。若 `RUN` 是空的，過幾秒再列一次。若檢查失敗，不會發布任何東西：把失敗記在發布 Issue，標籤留給維護者決定是否移動或刪除。

### 7. 發布 GitHub Release

```bash
ASSETS=$(mktemp -d)
gh run download "$RUN" --name "release-candidate-v$VERSION" --dir "$ASSETS"
(cd "$ASSETS" && shasum -a 256 -c SHA256SUMS)
gh release create "v$VERSION" --verify-tag --latest \
  --title "OrcaPen SC PDK $VERSION" \
  --notes-file notes.md --generate-notes --notes-start-tag "v$PREVIOUS" \
  "$ASSETS/docs-site.tar.gz" "$ASSETS"/dist/* "$ASSETS/SHA256SUMS"
```

`RUN` 是第 6 步的 Prepare release 執行。`notes.md` 是第 2 步審閱過的草稿。`--generate-notes` 會在後面附上自上一個套件標籤以來、依 label 分組的 PR 清單。`--latest` 讓套件版本保持標示為 Latest，即使有較新的資料發布。

### 8. 檢查發布結果

```bash
curl -fsS https://ncuphy-ltlab.github.io/orcapen-sc-pdk/docs-release.json
curl -fsS https://ncuphy-ltlab.github.io/orcapen-sc-pdk/askr-versions.json
curl -fsS https://ncuphy-ltlab.github.io/orcapen-sc-pdk/en/askr-versions.json
gh release view "v$VERSION"
```

`docs-release.json` 的 `packageVersion` 是 `$VERSION`。兩個版本選單都把 `$VERSION` 列為最新，並列出每個較早的版本；打開其中一個，例如 `/v$PREVIOUS/`。Release 有四個檔案。

接著在乾淨的專案中從標籤安裝。括號讓它在子 shell 中執行，目前的 shell 仍留在儲存庫內，供第 9 步使用：

```bash
(
  cd "$(mktemp -d)" &&
  uv init --python 3.12 &&
  uv add "orcapen-sc-pdk @ git+https://github.com/NCUPHY-LTLab/orcapen-sc-pdk.git@v$VERSION" &&
  uv run python -c "import importlib.metadata as m; print(m.version('orcapen-sc-pdk'))"
)
```

它會印出 `$VERSION`。接著檢查指向固定外部版本的連結仍然有效（它會逐一請求，所以不屬於 PR 的 CI）：

```bash
uv run python scripts/check_pinned_links.py
```

有任何連結不是 200 時，它會以非零狀態結束，並印出檔案、行號與網址。把結果記在發布 Issue，然後關閉它。

### 9. 把 `main` 帶回 `develop`

```bash
git fetch origin
git diff --stat origin/develop...origin/main
```

一般發布後這個命令不會印出任何東西：推進的合併提交與推進當時的 `develop` 內容相同，所以 `develop` 不缺 `main` 的任何東西。若它列出檔案（例如 hotfix 之後），就用一個進 `develop` 的 PR 帶回來，並以合併提交合併：

```bash
git switch -c "sync/v$VERSION" origin/main
git push -u origin "sync/v$VERSION"
gh pr create --base develop --title "Bring v$VERSION back to develop" --body-file sync.md
```

若有衝突，在該分支上執行 `git merge origin/develop` 解決。

## 回滾與 hotfix

- **已合併的變更有誤，但尚未發布。** 用一個進 `develop` 的 PR 還原它：在已合併的 PR 上按 GitHub 的 **Revert**，或在新分支上執行 `git revert -m 1 <merge-commit>`。
- **最新的版本有缺陷。** 把 `PREVIOUS` 設為該版本、`VERSION` 設為它的下一個 PATCH，再從它的標籤開分支：

  ```bash
  git switch -c "hotfix/$VERSION" "v$PREVIOUS"
  ```

  進 `main` 的 PR 包含修正，以及 `$VERSION` 的第 2 步變更。接著執行第 4 到第 9 步；第 9 步會把修正帶回 `develop`。
- **已發布的標籤不移動。** 使用者會固定在它上面；有問題的版本由 PATCH 版本取代。

## 誰執行發布 {#who-runs-releases}

上述每一步，包括合併推進 PR、推送標籤與發布 Release，都由 Architecture Lead 依維護者記在 [AGENTS.md](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/main/AGENTS.md#releases) 的授權執行。本頁不涵蓋模擬資料發布（`data-YYYY.MM.DD-rN`）、下游專案的版本釘選與對外公告；這些仍由維護者處理。
