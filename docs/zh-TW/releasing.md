---
title: "發布流程"
sidebar: development
---

合併進 `develop` 的每項變更，都會隨一個有版號的版本交到使用者手上。本頁是完整的發布程序：先決定版號，再依步驟把 `develop` 推進 `main`、在 `main` 打標籤，並把套件與文件發布成 GitHub Release。每一步都由本儲存庫的 Architecture Lead（維護本儲存庫的代理工作階段）執行，見[誰執行發布](#who-runs-releases)。

發布有三條路徑：

- **PATCH 或 MINOR：**[發布步驟](#release-steps)第 1 到 9 步。
- **MAJOR：**先發[release candidate](#major-releases-start-with-a-release-candidate)，再做第 2 到 9 步。
- **Hotfix：**`develop` 已經有還不能發布的變更時，從上一版的標籤做出的 PATCH（見 [hotfix](#hotfix)）。

## 版號 {#version-numbers}

版號依 [Semantic Versioning](https://semver.org/)，並對版圖多一項承諾：**同樣的參數畫出同樣的版圖。**同樣的參數呼叫 cell，若畫出的幾何、使用的圖層編號或連接埠改變，就是 MAJOR。唯一的例外是原本的幾何違反本 PDK 文件自己寫明的規則（例如[建構規則](contributing/rules.md)）：修正它算 PATCH，Release 說明要列出需要重建的版圖。其餘照下表。

| 升版 | 時機 | 本元件庫的例子 |
| --- | --- | --- |
| MAJOR | 同樣的參數畫出不同的幾何、圖層編號或連接埠；或使用者必須修改程式或環境：移除或改名 cell、拒絕原本接受的輸入、相依套件的不相容更新。 | 3.0.0 讓 `launcher` 的集總連接埠薄片比焊墊窄 2 µm（幾何）、為宣告元件語意的 cell 加上 `net:<id>` 連接埠（連接埠），並移除 `straight`；2.0.0 變更了每個晶粒與表面圖層的 GDS 編號（圖層編號）。 |
| PATCH（規則修正） | 原本的幾何違反本 PDK 寫明的規則。Release 說明列出需要重建的版圖。 | `resonator(route_to_qubit_resonator_segment=True)` 在佈線之前就推導蝕刻，切斷了佈線的金屬，違反 [R13](contributing/companion-layers.md#r13)。依這項承諾，修正算 PATCH，用這個選項建立的版圖要重建。 |
| MINOR | 新增內容，既有用法畫出的版圖不變。 | 新的 cell，例如浮接方形焊墊量子位元；或新的函式，例如 `tech.custom_layer_level`。 |
| PATCH | 不改變任何可用版圖的修正，以及文件。 | 3.0.1：s-bend 與 all-angle 佈線策略原本用預設參數會失敗，現在可以佈線。 |

一個版本中的 PR 若只改文件與儲存庫工具（CI、測試、不屬於套件的腳本），就是 PATCH。工具的變更只有隨發布進入 `main` 後才會在那裡生效。

## Label {#labels}

每個進 `develop` 的 PR 在審查前標上一個影響 label：`breaking`（MAJOR）、`enhancement`（MINOR），或 `bug`、`documentation`（PATCH）。只改儲存庫工具的 PR 不標。上一個 `vX.Y.Z` 標籤之後合併的 PR 中，最高的 label 決定這次升哪一位。

[`.github/release.yml`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/main/.github/release.yml) 依這些 label 為 GitHub 產生的 PR 清單分組；沒有 label 的 PR 會列在「Other changes」。只負責推動發布的 PR，也就是準備（第 2 步）、推進（第 3 步）與帶回 `develop`（第 9 步）的 PR，改標 `release`，它們就不會出現在清單中。

```bash
gh pr edit <pr> --add-label documentation   # 為開啟中的 PR 加上 label
```

## 開始之前

所有命令都在本儲存庫的檢出目錄、同一個 shell 中執行，讓變數從一步帶到下一步。`PREVIOUS` 是最新的套件版本，也就是標為 Latest 的 Release；`VERSION` 是這次要發布的版本。

```bash
git fetch origin --tags
PREVIOUS=$(gh release view --json tagName --jq '.tagName | ltrimstr("v")')
git log --oneline --first-parent "v$PREVIOUS"..origin/develop
gh run list --branch develop --event push --commit "$(git rev-parse origin/develop)"
```

`git log` 列出上次發布後的合併；不是空的就發布。`gh run list` 列出的每個執行都必須是 `success`。被新 commit 取代而取消的執行不算；看上面那個 head commit 的執行。

開始時，`develop` 的 push 檢查可能還在執行；這時可以先做第 1、2 步。有檢查失敗就停下發布，先修好 `develop`。第 3 步不等準備 PR 合併後啟動的 push 檢查：推進 PR 的 head 就是同一個 commit，它自己的檢查（第 4 步的合併條件）跑的是同樣的工作。

各步驟提到的草稿檔（`release-issue.md`、`prepare.md`、`notes.md`、`promotion.md`、`sync.md`、`body.md`）寫在檢出目錄之外的資料夾，避免被 `git` 命令收進去。`DRAFTS` 指向這個資料夾，下面每個命令都以 `"$DRAFTS/<名稱>.md"` 讀寫草稿。上一次發布留在那裡的檔案可以直接覆寫；第 1、2 步會用 [`.github/release/`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/tree/develop/.github/release) 中骨架的新複本取代它們的草稿。

```bash
DRAFTS="$HOME/orcapen-release-drafts"
mkdir -p "$DRAFTS"
```

骨架以雙大括號的預留位置標出每個要填的地方：裡面是變數名稱，例如 {{VERSION}}，或該寫什麼，例如 {{the line it printed}}。複製的命令會用 shell 變數填好 {{VERSION}}、{{PREVIOUS}} 與 {{ISSUE}}；其餘的預留位置都要手動換掉。下列命令列出草稿中還沒換掉的預留位置；草稿完成時，它不會印出任何內容：

```bash
grep -nF '{{' "$DRAFTS/<名稱>.md"
```

整個發布都在同一個 shell 中進行。若不得不開新的 shell，要把後面的步驟會讀的每個變數重新設定：

- `DRAFTS`：如上。
- `VERSION` 與 `ISSUE`：在第 1 步設定（release candidate 的 `VERSION` 在 release candidate 一節設定）。
- `PREVIOUS`：上面設定的，也就是你開始時標為 Latest 的 Release；不要在發布後重新執行查詢，它會得到 `VERSION`。
- `RUN`：第 6 步設定的工作流程執行編號（release candidate 在該節第 2 項設定）；以及 `PAGES_RUN`，在第 5 步設定，只在重跑失敗的 Pages 執行時才用到。

## 發布步驟 {#release-steps}

### 1. 開發布 Issue {#open-the-release-issue}

先預覽產生的清單。清單中最高的分組決定升哪一位（見 [Label](#labels)）：「Breaking changes」是 MAJOR，「New features」是 MINOR，「Fixes」或「Documentation」是 PATCH。「Other changes」是沒有 label 的 PR，不會拉高版號，所以只有「Other changes」就是 PATCH。依結果設好 `VERSION`。第 2 到 9 步都會讀 `VERSION` 與 `ISSUE`，兩者都在這一步設定；不得不開新的 shell 時，要重新設定哪些變數，見「開始之前」。

```bash
gh api repos/NCUPHY-LTLab/orcapen-sc-pdk/releases/generate-notes \
  -f tag_name=next -f target_commitish=develop \
  -f previous_tag_name="v$PREVIOUS" --jq .body
VERSION=3.0.2    # 這次要發布的版本
```

Issue 內文從骨架 [`.github/release/release-issue.md`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/develop/.github/release/release-issue.md) 開始，和本儲存庫的每張 Issue 一樣用繁體中文寫。把它複製成草稿，並填好版本號：

```bash
git show origin/develop:.github/release/release-issue.md |
  sed -e "s/{{VERSION}}/$VERSION/g" -e "s/{{PREVIOUS}}/$PREVIOUS/g" \
  > "$DRAFTS/release-issue.md"
```

再換掉其餘的預留位置，每一個都寫明該填什麼：升哪一位、它的 label、上面清單中的 PR、#147 那一行、不得改變的事，以及待決定的事。`grep -nF '{{' "$DRAFTS/release-issue.md"` 不再印出任何內容時，開 Issue。`gh issue create` 會印出新 Issue 的網址，`sed` 留下它的編號：

```bash
ISSUE=$(gh issue create --title "OrcaPen SC PDK $VERSION" \
  --body-file "$DRAFTS/release-issue.md" | sed 's|.*/||')
echo "$ISSUE"    # 發布 Issue 的編號
```

MINOR 或 MAJOR 版本要先對架構入口 [#147](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/issues/147) 回顧一輪，並把結果記在那裡。MAJOR 版本接著走 [release candidate](#major-releases-start-with-a-release-candidate)。

### 2. 準備 `develop` {#prepare-develop}

`pyproject.toml` 是唯一手寫版本號的地方。文件建置會把它寫進頁面、版本選單與徽章；有一個測試會找出 `README.md` 與文件原始檔中寫了其他版本的每一處。

```bash
git switch -c "release/$ISSUE-prepare-$VERSION" origin/develop
```

1. **版本。** `uv version` 會設定 `pyproject.toml` 的 `version`，並同時更新 `uv.lock`，不改其他東西。`--no-sync` 不動你的環境。它回報 `orcapen-sc-pdk $PREVIOUS => $VERSION`。

   ```bash
   uv version --no-sync "$VERSION"
   ```

2. **README。** 把 `README.md` 中每一處 `$PREVIOUS` 改成 `$VERSION`，再執行版本測試；若它又指出其他行，改完再執行，直到通過。

   ```bash
   PREVIOUS="$PREVIOUS" VERSION="$VERSION" \
     perl -pi -e 's/\Q$ENV{PREVIOUS}\E/$ENV{VERSION}/g' README.md
   uv run python -m pytest tests/test_docs_versioning.py -k VersionSourceTests
   ```

3. **版本頁。** 在 `docs/home/versions.md` 與 `docs/zh-TW/home/versions.md` 目前版本那一列的正下方，加上 `PREVIOUS`（到現在為止的 Latest）的一列。下列命令複製同一頁中目前版本那一列下面的第一列（它是 `PREVIOUS` 的前一版），把複本中每一處版本都改成 `$PREVIOUS`，再插在目前版本那一列與它之間。每一頁保留自己的文字：英文那一列連到 `/v$PREVIOUS/en/` 版文件，中文那一列連到 `/v$PREVIOUS/`。只執行一次；之後 `git diff --stat` 顯示每一頁各多一行。

   ```bash
   PREVIOUS="$PREVIOUS" perl -pi -e '
     if ($copy_next) {   # PREVIOUS 前一版的那一列
       ($old) = /^\| (\S+) \|/;
       ($row = $_) =~ s/\Q$old\E/$ENV{PREVIOUS}/g;
       print $row;       # 它的複本改寫成 PREVIOUS，放在它上面
       $copy_next = 0;
     }
     $copy_next = 1 if /^\| \{\{< var version >\}\}/;   # 目前版本那一列
   ' docs/home/versions.md docs/zh-TW/home/versions.md
   git diff --stat docs/home/versions.md docs/zh-TW/home/versions.md
   ```
4. **較早的文件。** 把 `PREVIOUS`（不是 `VERSION`）的文件封存檔加到 `docs/releases-history.json` 的最後一筆。Pages 會下載清單中的每個封存檔，放在 `/v<版本>/` 下提供（見[文件與網站](docs-publishing.md#preserve-released-documentation)）。下列命令從該 Release 的 `SHA256SUMS` 讀出 SHA-256 並加上這一筆；之後 `git diff` 只會顯示新增的這一筆：

   ```bash
   SHA=$(gh release download "v$PREVIOUS" --pattern SHA256SUMS --output - |
     awk '$2 == "docs-site.tar.gz" {print $1}')
   jq --arg v "$PREVIOUS" --arg sha "$SHA" \
     '. + [{version: $v, tag: "v\($v)", asset: "docs-site.tar.gz", sha256: $sha}]' \
     docs/releases-history.json > "$DRAFTS/history.json" &&
     mv "$DRAFTS/history.json" docs/releases-history.json
   ```

   以 `PREVIOUS` 為 3.0.0（發布 3.0.1 時）為例，一筆的完整內容是：

   ```json
   {
     "version": "3.0.0",
     "tag": "v3.0.0",
     "asset": "docs-site.tar.gz",
     "sha256": "e37d386838e46c5939f4d79ff4464028b4e84f0f00508ae7ddb53e04559e283a"
   }
   ```

5. **MAJOR 版本**另在兩個版本頁加上「從 N.x 升級」一節（錨點 `#upgrading-from-Nx`），列出每項破壞性變更與使用者要改的地方，並由「入門」、「概覽」與 README 連過去。
6. **固定連結。** 檢查指向外部固定版本的連結都還能開啟。新標籤還不存在，所以它的連結只列為略過、不請求。第 3 項剛連上的 `PREVIOUS` 文件，要等這次發布部署後才會提供，所以它的兩個連結（兩個版本頁各一個）在這裡會回 404，命令以 1 結束。這是預期的。其他連結都必須有回應。第 8 步在部署後再檢查一次，那時不能有任何失敗。這一項的佐證是摘要那一行與兩行失敗的連結。

   ```bash
   uv run python scripts/check_pinned_links.py --skip-current-version
   ```

PR 內文從骨架 [`.github/release/prepare-pr.md`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/develop/.github/release/prepare-pr.md) 開始。把它複製成草稿，並填好版本號與 Issue：

```bash
git show origin/develop:.github/release/prepare-pr.md |
  sed -e "s/{{VERSION}}/$VERSION/g" -e "s/{{PREVIOUS}}/$PREVIOUS/g" \
    -e "s/{{ISSUE}}/$ISSUE/g" > "$DRAFTS/prepare.md"
```

骨架依照 PR 範本。它對發布 Issue 寫 `Refs`，不用 `Closes`：Issue 要開到第 8 步。Acceptance 為上面第 1 到 6 項各放一個方塊，編號與項目相同，接著是 Diff 與 Checks 兩個方塊。刪掉不適用項目的方塊，其餘的編號不變：release candidate 刪掉第 3、4 項，只有 MAJOR 版本保留第 5 項。Checks 以外留下的每個方塊，把預留位置換成它指名的證據（命令輸出的那一行），再勾選。Boundaries 留空，除非有審查意見以 `document` 或 `observe` 回覆；CI change 與 Open decisions 沒有內容時寫「None.」。內文最後是[發布說明](#release-notes)，放在它的兩行標記之間。CI 要等 PR 開啟後才第一次執行，所以 Checks 方塊在那之前保留預留位置：開 PR 之前，`grep -nF '{{' "$DRAFTS/prepare.md"` 只印出那一行。

提交、推送並開 PR。只加入下面合併條件列出的檔案，不用 `git commit -a`。

```bash
git add pyproject.toml uv.lock README.md docs/home/versions.md \
  docs/zh-TW/home/versions.md docs/releases-history.json
```

MAJOR 版本另外加入第 5 項連過去的四個頁面：

```bash
git add docs/getting-started.md docs/zh-TW/getting-started.md \
  docs/index.qmd docs/zh-TW/index.qmd
```

commit 訊息照本儲存庫其他 commit 的寫法；代理會加上它慣用的共同作者行，不需要其他東西。

```bash
git commit -m "Prepare develop for OrcaPen SC PDK $VERSION (#$ISSUE)"
git push -u origin "release/$ISSUE-prepare-$VERSION"
gh pr create --base develop --label release \
  --title "Prepare develop for OrcaPen SC PDK $VERSION" \
  --body-file "$DRAFTS/prepare.md"
```

`gh pr create` 開出的 PR 直接是 Ready，不是草稿，所以 CI 與 Codex 審查立刻啟動。兩個必要檢查都結束後，下列命令印出 Checks 方塊要引用的兩行：`orcapen-ci` 的執行，以及 `cross-review-gate` 的結果（寫明 Codex 審查的是哪個 commit）。

```bash
gh pr checks <pr> --json name,state,link,description \
  --jq '.[] | select(.name == "orcapen-ci" or .name == "cross-review-gate")
    | "\(.name) \(.state) \(.link) \(.description)"'
```

把這兩行放進草稿的 Checks 方塊、取代它的預留位置，勾選後更新 PR 說明；編輯說明不會啟動 CI。做過一輪修正（見下文）之後，用同樣的方式改引用新的執行。

```bash
gh pr edit <pr> --body-file "$DRAFTS/prepare.md"
```

下列三項都成立時，以 merge commit 合併：

- `gh pr checks <pr>` 顯示 `orcapen-ci` 與 `cross-review-gate` 都是 `pass`。它也會列出其他檢查，例如 `signal`；必要的只有這兩個。`orcapen-ci` 要等其他工作跑完才會出現。`cross-review-gate` 要等 Codex 的審查貼出後才會回報。檢查約需 20 分鐘，等這麼久是正常的；可用 `gh pr checks <pr> --watch` 等待。
- `git diff --stat origin/develop...HEAD` 只列出 `pyproject.toml`、`uv.lock`、`README.md`、兩個版本頁與 `docs/releases-history.json`；MAJOR 版本另加連到升級一節的 `docs/getting-started.md`、`docs/index.qmd` 與它們在 `docs/zh-TW/` 下的對應頁面。release candidate 不改 `docs/releases-history.json`。
- PR 說明已完成：`gh pr view <pr> --json body --jq .body | grep -nF '{{'` 不印出任何內容，而且發布說明保留骨架的每一個標題。

Codex 或審查者提出意見時，做一輪修正。單純推送不會啟動新的 Codex 審查，所以要全部做到：

1. 在 PR 上逐條回覆意見，並解決它的對話。ruleset 要求所有對話都解決後才能合併。
2. 把 PR 轉成草稿（`gh pr ready <pr> --undo`）。
3. 推送修正。
4. 再把 PR 標為 Ready（`gh pr ready <pr>`）。標為 Ready 時，Codex 會重新審查。

編輯 PR 說明不會啟動 CI。CI 在 PR 開啟、重新開啟、推送與標為 Ready 時啟動，所以每一輪修正都會再跑一次檢查，約 20 分鐘。

```bash
gh pr merge <pr> --merge
```

### 3. 開推進 PR

準備 PR 一合併就開推進 PR。不要等這次合併在 `develop` 啟動的 push 檢查：推進 PR 的 head 就是同一個 commit，它自己的 `orcapen-ci` 與 `cross-review-gate`（第 4 步的合併條件）檢查同樣的內容。

```bash
gh pr create --base main --head develop --label release \
  --title "Promote develop to main: OrcaPen SC PDK $VERSION" \
  --body-file "$DRAFTS/promotion.md"
```

使用 PR 範本。在 `Issue:` 那一行連到發布 Issue，並寫 `Refs #$ISSUE`，讓 Issue 保持開啟到第 8 步。下列六個標題取代範本的 Acceptance 清單，證據寫在**驗證**，3.0.2 的推進 PR 就是這樣寫。內文寫明：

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

只在 `orcapen-ci` 與 `cross-review-gate` 都顯示 `pass` 時合併；檢查約需 20 分鐘。使用 merge commit：squash 或 rebase 會在 `main` 留下 `develop` 沒有的 commit，之後的推進就會衝突。

推進 PR 的 head 是 `develop`，所以推送到準備分支不會改變它。推進 PR 上的審查意見需要修改時：照第 2 步回覆意見並解決對話，把推進 PR 轉成草稿（`gh pr ready <promotion-pr> --undo`），讓修正經由它自己的 PR 合併進 `develop`，等推進 PR 的 head 包含這項修正後，再把它標為 Ready（`gh pr ready <promotion-pr>`）。標為 Ready 時，CI 與 Codex 審查會重新執行。hotfix 的 PR 有自己的 head，見 [hotfix](#hotfix)。

從這裡到第 6 步請不要中斷：Pages 部署後，網站就會請使用者安裝 `v$VERSION`，而這個標籤要到第 6 步推送後才存在。

### 5. 等待 Pages 部署

```bash
git fetch origin
PAGES_RUN=$(gh run list --workflow pages.yml --branch main \
  --commit "$(git rev-parse origin/main)" --json databaseId --jq '.[0].databaseId // empty')
test -n "$PAGES_RUN" && gh run watch "$PAGES_RUN" --exit-status
```

watch 必須以 `success` 結束；沒有成功的 Pages 執行，發布工作流程會拒絕標籤。`PAGES_RUN` 是空的，表示執行還沒開始；過幾秒再列一次。

### 6. 為 `main` 打標籤

和先前的版本一樣，在 `main` 的 HEAD 打輕量標籤：

```bash
git tag "v$VERSION" origin/main
git push origin "v$VERSION"
RUN=$(gh run list --workflow release.yml --branch "v$VERSION" --json databaseId --jq '.[0].databaseId // empty')
test -n "$RUN" && gh run watch "$RUN" --exit-status
```

推送會啟動 **Prepare release**（`.github/workflows/release.yml`）。它檢查標籤正好是 `vX.Y.Z`、與 `pyproject.toml` 的版本相同、指向 `main` 的 HEAD，而且該 commit 有一次成功的 `main` Pages 執行。接著把那次執行的網站打包成 `docs-site.tar.gz`，建置 wheel 與 sdist，寫出 `SHA256SUMS`，四個檔案一起上傳為 artifact `release-candidate-v$VERSION`。`RUN` 是空的，就過幾秒再列一次。watch 以 `success` 結束後再做第 7 步。

### 7. 發布 GitHub Release

從第 2 步已合併的準備 PR 取出發布說明：

```bash
gh pr view <prepare-pr> --json body --jq .body | tr -d '\r' |
  sed '1,/^<!-- release-notes:start -->/d; /^<!-- release-notes:end -->/,$d' \
  > "$DRAFTS/notes.md"
ASSETS=$(mktemp -d)
gh run download "$RUN" --name "release-candidate-v$VERSION" --dir "$ASSETS"
(cd "$ASSETS" && shasum -a 256 -c SHA256SUMS)
gh release create "v$VERSION" --verify-tag --latest \
  --title "OrcaPen SC PDK $VERSION" \
  --notes-file "$DRAFTS/notes.md" --generate-notes --notes-start-tag "v$PREVIOUS" \
  "$ASSETS/docs-site.tar.gz" "$ASSETS"/dist/* "$ASSETS/SHA256SUMS"
```

`--generate-notes` 會在後面附上上一個套件標籤之後、依 label 分組的 PR 清單。`--latest` 讓套件 Release 即使在有較新的資料 Release 時仍標為 Latest。

### 8. 檢查發布結果

```bash
curl -fsS https://ncuphy-ltlab.github.io/orcapen-sc-pdk/docs-release.json
curl -fsS https://ncuphy-ltlab.github.io/orcapen-sc-pdk/askr-versions.json
curl -fsS https://ncuphy-ltlab.github.io/orcapen-sc-pdk/en/askr-versions.json
gh release view "v$VERSION"
```

`docs-release.json` 的 `packageVersion` 是 `$VERSION`。兩個版本選單都把 `$VERSION` 列為最新版，並列出每個較早的版本；開啟其中一個，例如 `/v$PREVIOUS/en/`。Release 顯示四個檔案。

接著在乾淨的專案中從標籤安裝，啟用 PDK 並建立一個 cell。括號讓 shell 留在儲存庫目錄：

```bash
(
  cd "$(mktemp -d)" &&
  uv init --quiet --python 3.12 &&
  uv add --quiet "orcapen-sc-pdk @ git+https://github.com/NCUPHY-LTLab/orcapen-sc-pdk.git@v$VERSION" &&
  uv run python -c '
import importlib.metadata
import gdsfactory as gf
from orcapen_sc_pdk.pdk import activate

activate()
cell = gf.get_component("launcher")
print(importlib.metadata.version("orcapen-sc-pdk"), cell.name, sorted(p.name for p in cell.ports))
'
)
```

它印出 `$VERSION`、cell 名稱與 `['o_lumped', 'o_neck', 'o_pad']`。再請求每個固定連結，包括這一版自己的標籤連結：

```bash
uv run python scripts/check_pinned_links.py
```

最後一行是 `0 failed`；否則它會印出每個沒有回應 200 的連結所在的檔案、行號與網址。把這三項結果記在發布 Issue，然後關閉它。

### 9. 把 `main` 帶回 `develop`

```bash
git fetch origin
git diff --stat origin/develop...origin/main
```

一般發布後這裡不會印出任何內容：推進的 merge commit 與推進當時的 `develop` 內容相同。若列出檔案（例如 hotfix 之後），用一個進 `develop` 的 PR 帶回，並以 merge commit 合併：

```bash
git switch -c "sync/v$VERSION" origin/main
git push -u origin "sync/v$VERSION"
gh pr create --base develop --label release \
  --title "Bring v$VERSION back to develop" --body-file "$DRAFTS/sync.md"
```

若有衝突，在該分支上用 `git merge origin/develop` 解決。

## 發布說明 {#release-notes}

手寫的說明交代使用上一版的人需要知道什麼；`--generate-notes` 附在後面的清單會列出每個 PR。不要重複那份清單：只有在 PR 能說明某一點時才提它。說明是[準備 PR 骨架](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/develop/.github/release/prepare-pr.md)最後 `<!-- release-notes:start -->` 與 `<!-- release-notes:end -->` 之間的區塊；第 7 步從已合併的準備 PR 取出這個區塊。每個標題都保留，不適用的寫「None.」，讓讀者知道這一項檢查過。說明以英文撰寫，與 Release 頁面一致。

- **開頭一句：**升哪一位，以及使用上一版的專案要做什麼。
- **Highlights（重點）：**使用者會注意到的變更，寫幾行即可，不逐一列出 PR。一項變更同時有 Issue 與 PR 時兩者都寫，Issue 在前，例如「(#177, #180)」。只有工具變更的版本，套件與文件都沒有可報告的變更；寫一行點出工具即可，如 3.0.2 的做法（「Repository tooling: CI runs both Python versions in parallel, ...」）。
- **Breaking changes and how to upgrade（破壞性改動與升級方式）：**MAJOR 版本逐項各寫一行，並連到「從 N.x 升級」一節。
- **Layouts to rebuild（需要重建的版圖）：**版圖會改變的 cell 與參數，以及原因：MAJOR 版本的每項幾何變更，以及 PATCH 的每項[規則修正](#version-numbers)。
- **Known limits（已知限制）：**使用者可能遇到的未解問題，附上 Issue。
- **Assets（檔案）：**第 7 步附上的檔案。第 2 步的複製命令已把 `$VERSION` 寫進安裝命令與兩個套件檔名。release candidate 沒有 `docs-site.tar.gz`，刪掉那一行。

## MAJOR 版本先發 release candidate {#major-releases-start-with-a-release-candidate}

release candidate（RC）讓下游專案在新版本定案前，先用它重建版圖。RC 從 `develop` 發出；`main` 與文件網站都不變。

1. 做[第 1 步](#open-the-release-issue)，再以 RC 版本做[第 2 步](#prepare-develop)：`VERSION` 設為 `X.Y.ZrcN`（N 從 1 開始），且不做版本頁與歷史清單（第 3、4 項），這兩項留到正式版。說明草稿列出破壞性變更。第 6 項不能有任何失敗：release candidate 不為 `PREVIOUS` 加一列，所以每一份封存的文件都有回應。

   ```bash
   VERSION=4.0.0rc1   # 這次要發的 release candidate
   ```

2. 準備 PR 合併後，在 `develop` 的最新 commit 打標籤。標籤推送前不要再合併其他 PR 進 `develop`：標籤不在 `develop` 最新 commit 上時，工作流程會拒絕。

   ```bash
   git fetch origin
   git tag "v$VERSION" origin/develop
   git push origin "v$VERSION"
   RUN=$(gh run list --workflow release.yml --branch "v$VERSION" --json databaseId --jq '.[0].databaseId // empty')
   test -n "$RUN" && gh run watch "$RUN" --exit-status
   ```

   這次執行檢查標籤與 `pyproject.toml` 的版本相同、指向 `develop` 的最新 commit，接著把 wheel、sdist 與 `SHA256SUMS` 上傳為 `release-candidate-v$VERSION`。它不需要 Pages 執行，也不產生 `docs-site.tar.gz`。

3. 以 prerelease 發布，不標 Latest：

   ```bash
   gh pr view <prepare-pr> --json body --jq .body | tr -d '\r' |
     sed '1,/^<!-- release-notes:start -->/d; /^<!-- release-notes:end -->/,$d' \
     > "$DRAFTS/notes.md"
   ASSETS=$(mktemp -d)
   gh run download "$RUN" --name "release-candidate-v$VERSION" --dir "$ASSETS"
   (cd "$ASSETS" && shasum -a 256 -c SHA256SUMS)
   gh release create "v$VERSION" --verify-tag --prerelease --latest=false \
     --title "OrcaPen SC PDK $VERSION" \
     --notes-file "$DRAFTS/notes.md" --generate-notes --notes-start-tag "v$PREVIOUS" \
     "$ASSETS"/dist/* "$ASSETS/SHA256SUMS"
   ```

4. 已知的下游專案用 RC 重建版圖後沒有無法解釋的差異，或維護者指示繼續，RC 就算沒有問題。把結果記在發布 Issue。需要修正時照常合併進 `develop`，再發下一個 RC（`rc2`）。

5. 設 `VERSION=X.Y.Z`，做第 2 到 9 步。這次第 2 步把版本從 `X.Y.ZrcN` 改成 `X.Y.Z`，並為 `PREVIOUS`（上一個正式版）加上版本頁的一列與歷史清單的一筆。

## 步驟失敗時

| 步驟 | 失敗的情況 | 怎麼做 |
| --- | --- | --- |
| 5 | Pages 執行失敗。 | 沒有部署，也沒有打標籤；網站仍顯示 `PREVIOUS`。若是暫時性失敗（下載或執行環境錯誤），用 `gh run rerun "$PAGES_RUN" --failed` 重跑。否則用進 `develop` 的 PR 修正原因，再從第 3 步重新推進；`VERSION` 不變。 |
| 6 | 標籤推送不上去。 | 網站已經上線，安裝命令指向一個還不存在的標籤。原因排除後立刻推送。當天無法推送時，記在發布 Issue 並詢問維護者。 |
| 6 | 標籤推送後 **Prepare release** 失敗。 | 標籤已經存在，網站上的安裝命令可以用，只是還沒有 Release 頁面。暫時性失敗用 `gh run rerun "$RUN" --failed` 重跑。若是檢查失敗，記在發布 Issue 並保留標籤：移動或刪除已發布的標籤由維護者決定。修正隨下一個 PATCH 發布。 |
| 7 | `gh release create` 失敗。 | `gh release view "v$VERSION"` 找不到 Release 時，重做第 7 步。Release 已建立但缺檔案時，用 `gh release upload "v$VERSION" <檔案>...` 補上。要修正已發布的說明，先用 `gh release view "v$VERSION" --json body --jq .body > "$DRAFTS/body.md"` 存下完整內文，修改後執行 `gh release edit "v$VERSION" --notes-file "$DRAFTS/body.md"`。 |

## 復原與 hotfix {#hotfix}

- **已合併但尚未發布的變更有誤。** 用一個進 `develop` 的 PR 還原它：在已合併的 PR 上按 GitHub 的 **Revert**，或在新分支上執行 `git revert -m 1 <merge-commit>`。
- **最新的 Release 有缺陷。** 若該版之後合併進 `develop` 的 PR 都是 `bug`、`documentation` 或工具變更，就在 `develop` 修正，照一般流程發 PATCH。若 `develop` 已經有還不能發布的 `enhancement` 或 `breaking` 變更，就改從該版的標籤做 hotfix。把 `PREVIOUS` 設為該版、`VERSION` 設為它的下一個 PATCH，再從標籤建立分支：

  ```bash
  git switch -c "hotfix/$VERSION" "v$PREVIOUS"
  ```

  這個 PR 進 `main`，不進 `develop`。它標 `bug`，包含修正與 `$VERSION` 的第 2 步變更，並以 `Refs #$ISSUE` 連到發布 Issue。接著做第 4 到 9 步；第 9 步會把修正帶回 `develop`。hotfix PR 上的審查意見直接在它自己的分支上修正：回覆意見並解決對話，把 PR 轉成草稿（`gh pr ready <pr> --undo`），把修正推送到 `hotfix/$VERSION`，再把它標為 Ready（`gh pr ready <pr>`）。
- **已發布的標籤不移動。** 使用者會固定使用它；有問題的版本由新的 PATCH 取代。

## 誰執行發布 {#who-runs-releases}

上述每一步都由 Architecture Lead 執行，包括合併推進 PR、推送標籤與發布 Release，依據是記錄在 [AGENTS.md](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/main/AGENTS.md#releases) 的維護者授權。這項授權也涵蓋 release candidate：`vX.Y.ZrcN` 標籤與它的 prerelease。只有最新的版本會收到修正，較早的版本保留文件供查閱（見[文件版本](home/versions.md)）。本頁不涵蓋模擬資料 Release（`data-YYYY.MM.DD-rN`）、下游專案的版本釘選與對外公告；這些由維護者負責。
