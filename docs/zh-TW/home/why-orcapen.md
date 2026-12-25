---
title: "為什麼自行開發 OrcaPen"
description: "OrcaPen 與 SCGSim 搭配後能做到、現有版圖與模擬工具做不到的事，每項說法都附來源。"
sidebar: overview
---

我們自行開發 OrcaPen，是因為它的版圖與模擬是一起設計的。OrcaPen 的 cell 直接在版圖裡寫明模擬需要的資訊：哪些多邊形是導體、每個導體屬於哪個 Net、連接埠在哪裡。與 OrcaPen 搭配的電磁模擬套件 [SCGSim](https://ncuphy-ltlab.github.io/scgsim/) 讀取這些宣告，而不是從圖形推測。這樣的搭配帶來四個理由：

1. [SCGSim 能執行 GDSFactory 自家模擬套件沒有的分析](#designed-with-scgsim)。
2. [模擬裡的每塊金屬都能追回它來自哪個 cell 與哪個多邊形](#metal-source)。
3. [多晶粒覆晶堆疊由同一個 builder 產生，物理資訊保持一致](#stack-builder)。
4. [畫 cell 的同時就能執行模擬本身的檢查](#simulation-drc)。

每個理由都依序說明：我們需要什麼、現有工具在哪裡做不到或會限制我們、OrcaPen 怎麼做，以及證據。OrcaPen 與 SCGSim 的來源連結都指向固定的版本：OrcaPen 3.0.5 是 `develop` 的 `44da2a4` 版本，SCGSim 是 OrcaPen 現在鎖定的 4.5.0；`44da2a4` 當時鎖定的是 4.1.0（[`pyproject.toml`][op-pyproject]）。其他工具引用的是各自最新正式版的官方原始碼、文件或套件頁面，版本見下表。本頁每項說法都在 2026 年 12 月 20 日查證，關於 SCGSim 的說法又在 2026 年 12 月 25 日依 4.5.0 重新查證；之後的版本可能不同。

## 比較的工具 {#tools-compared}

| 工具 | 是什麼 | 查證版本 |
| --- | --- | --- |
| GDSFactory | OrcaPen 所依據的 Python 版圖函式庫 | [9.51.0][gf-tag]，即最新正式版；OrcaPen 鎖定 9.48.0，其 `layer_stack.py` 與 9.51.0 相同 |
| QPDK | GDSFactory 的超導量子 PDK | [0.4.4][qp-tag] |
| GSim | GDSFactory 的模擬套件，PyPI 上的 `gsim`，自述為「Electromagnetic simulation for photonics and electronics, powered by GDSFactory+」 | [0.12.0][gs-pypi] |
| Qiskit Metal | 超導元件設計框架，現以 Quantum Metal 之名發布 | [0.10.2][qm-pypi] |
| KQCircuits | IQM 以 KLayout 為基礎的超導電路設計函式庫 | [4.9.20][kq-tag] |

GSim 的原始碼原本發布在 `gdsfactory/gsim`，現在會轉址到 [`doplaydo/gsim-legacy`][gs-tag]。它原本的文件網站仍回應「找不到頁面」；這個儲存庫的[文件][gs-docs]是從 main 分支發布，不是從正式版發布，所以本頁引用 PyPI 上的版本與其標籤下的原始碼。

## 一覽 {#at-a-glance}

各欄標題寫出查證的版本：SCGSim 在 2026 年 12 月 25 日查證，其他工具與 OrcaPen 在 2026 年 12 月 20 日查證。

| | OrcaPen 3.0.5、SCGSim 4.5.0 | GDSFactory 9.51.0、QPDK 0.4.4、GSim 0.12.0 | Qiskit Metal 0.10.2 | KQCircuits 4.9.20 |
| --- | --- | --- | --- | --- |
| 版圖模型 | GDSFactory component（[OrcaPen][op-pyproject]、[SCGSim][sg-plan-calls]） | GDSFactory component（[GSim README][gs-readme-overview]） | `QComponent`，由 `make` 把選項轉成圖形（[原始碼][qm-qcomponent]） | KLayout 的版圖設計 API（[README][kq-readme]） |
| 多晶粒堆疊 | 由 `get_layer_stack(dies)` 產生 2 至 11 顆晶粒，並檢查間隙（[原始碼][op-get-stack]） | 每個 `LayerLevel` 各自設定 `zmin` 與 `thickness`（[GDSFactory][gf-layer-level]）；QPDK 的雙晶片堆疊把上晶片的每個高度各自寫成數字，`M2` 在 `zmin=10.0`（[QPDK][qp-flip-stack]） | 兩顆晶片、間隙手動設定，或從 CSV 讀入每層的 `z_coord` 與 `thickness`（[覆晶][qm-flipchip]、[多平面][qm-ls-columns]） | 由 `face_stack`、`substrate_height` 與 `chip_distance` 推出（[原始碼][kq-sim-stack]） |
| 從版圖準備的求解器 | Palace 靜電、本徵模態與 Driven；HFSS 本徵模態與 Driven Terminal；Q3D；Q2D（[文件][sg-calc-table]） | GSim：Palace Driven、本徵模態、BoundaryMode、靜電與靜磁；Meep；GDSFactory FDTD；femwell 熱模擬；femwell 與 gfem 截面模態；DEVSIM TCAD（[README][gs-readme-solvers]、[原始碼][gs-problem-types]、[模組][gs-modules]）。QPDK 的 Notebook：透過 `gplugins` 使用 HFSS、Q3D、Q2D、COMSOL 與 Elmer（[README][qp-readme-solvers]） | Ansys HFSS 與 Q3D renderer、Gmsh、Elmer、scikit-fem 求解器（[renderer][qm-renderers]、[README][qm-readme-fem]） | Ansys HFSS 與 Q3D、Gmsh 與 Elmer、Sonnet（[文件][kq-sim-tools]） |
| 能量參與率（EPR） | Palace 與 HFSS 本徵模態；MA、MS、SA 薄膜的表面 EPR，Palace Driven 也會依連接埠與頻率回報（[文件][sg-surface-epr-req]） | GSim 與 QPDK 的範例 Notebook 從 Palace 的 `port-EPR.csv` 讀出接面 EPR，QPDK 的 Notebook 另由各區域能量算出體積參與率；兩者的原始碼都沒有表面參與率的設定（[GSim Notebook][gs-epr-notebook]、[QPDK Notebook][qp-epr-notebook]、[原始碼][gs-domains]） | `EPRanalysis` 透過 pyEPR 與 Ansys 計算，耗散來源包含介電表面（[原始碼][qm-epr]） | 由 HFSS 或 Elmer 算出能量積分，再以 `export_epr.py` 算 EPR（[文件][kq-epr]） |
| 求解前的檢查 | Simulation DRC 在產生網格之前建出 3D 模型，並找出網格產生器無法處理的地方（[OrcaPen](../simulation/check-layout.qmd)、[SCGSim][sg-sim-drc]） | GSim：先檢查設定，`mesh()` 之後再檢查網格（[設定][gs-validate-config]、[網格][gs-validate-mesh]）。QPDK：在版圖上檢查集總連接埠的 sheet，在網格裡檢查連接埠是否接到金屬（[sheet][qp-port-sheet]、[網格][qp-port-mesh]） | 形狀設計規則與豁免，`validate(design)`；模擬問題的連接埠、pin 與接面，以及 renderer 能否執行該研究（[README][qm-readme-drc]、[問題][qm-problem-validate]、[renderer][qm-check-backend]） | 設定一致性，`validate_simulation`（[原始碼][kq-validate]） |

## SCGSim 能執行 GSim 沒有的分析 {#designed-with-scgsim}

**我們需要什麼。** 設計超導電路需要的不只是 S 參數：還有量子位元焊墊的電容矩陣、把接面當成集總電感時量子位元與共振腔的本徵模態，以及每個模態的能量參與率。能量參與率是模態電場能量落在各材料、表面與接面的比例；乘上該處的損耗正切，就得到這個損耗管道對模態損耗的貢獻（[SCGSim：Surface EPR][sg-epr-concept]）。我們也要在同一個模型上比較開源的 Palace 求解器與 ANSYS AEDT。

**現有工具在哪裡做不到。** GDSFactory 的模擬套件 GSim 把 GDSFactory 版圖交給 Palace、Meep、GDSFactory FDTD、femwell、gfem 與 DEVSIM。在 0.12.0 版：

- 沒有 ANSYS AEDT 後端：它的求解器表沒有列出（[README][gs-readme-solvers]），原始碼與相依套件也都沒有提到 AEDT、HFSS 或 Q3D（[原始碼][gs-tag]）。
- 不會寫出表面參與率的設定：它設定的 Palace 區域輸出是能量與探針項目，`add_domain_energy_postprocessing` 會依區域填入能量（[原始碼][gs-domains]、[輔助函式][gs-domain-energy]）。接面參與率出現在一個範例 Notebook，由它讀取 Palace 自己輸出的 `port-EPR.csv`（[Notebook][gs-epr-notebook]）。
- 它必須安裝 `gdsfactoryplus`（[`pyproject.toml`][gs-pyproject]），而 PyPI 標示該套件為專有授權（[PyPI][gdsfp-pypi]）。

QPDK 0.4.4 的範例 Notebook 透過 `gplugins` 套件而不是 GSim 使用 Ansys HFSS、Q3D 與 Q2D、COMSOL 與 Elmer，而且這些 Notebook 都沒有計算能量參與率（[README][qp-readme-solvers]、[Notebook][qp-notebooks]）。

Qiskit Metal 與 KQCircuits 都有 EPR 流程（見[一覽表](#at-a-glance)），但它們從各自的版圖模型出發，也就是 `QComponent` 或 KLayout cell，而不是 GDSFactory component。

GSim 也涵蓋 SCGSim 沒有的功能：Palace BoundaryMode 與靜磁、Meep、FDTD、熱模擬與 TCAD（[GSim README][gs-readme-solvers]、[GSim 原始碼][gs-problem-types]、[GSim TCAD][gs-tcad]、[SCGSim：支援的計算][sg-calc-table]、[SCGSim：尚未提供][sg-not-available]）。

**OrcaPen 怎麼做。** OrcaPen 的每個模擬用 cell 都在 `component_semantics` 紀錄裡宣告導體與連接埠，SCGSim 則從這份紀錄讀取導體、連接埠與接地貢獻，從不從圖形推測。SCGSim 起初是從 GSim 衍生的下游版本，現在有自己的幾何建構器、求解器轉接與結果讀取。在 OrcaPen 鎖定的版本，它能準備 Palace 靜電、本徵模態與 Driven，以及 AEDT 的 HFSS 本徵模態、HFSS Driven Terminal、Q3D 與 Q2D，而且每個 3D 計算求解的都是由 plan 建出的同一個模型。Palace 與 HFSS 本徵模態可依要求回報 EPR；MA、MS、SA 薄膜的表面 EPR 在 plan 上宣告一次，Palace 本徵模態、Driven、靜電與 HFSS 本徵模態都會讀取，Palace Driven 會對每個被激發的連接埠在每個頻率回報。

**證據。**

- SCGSim 的[支援的計算][sg-calc-table]、[每個 3D 計算求解同一個模型][sg-same-model]、[表面 EPR 的條件][sg-surface-epr-req]，以及 [MA、MS、SA 介面][sg-epr-interfaces]。
- SCGSim 原始碼：Palace 的[表面 EPR 設定][sg-surface-epr-src]，以及 HFSS 本徵模態的 [EPR 請求][sg-hfss-epr]。
- SCGSim 的[來源與範圍][sg-upstream]，以及[從 `component_semantics` 讀取導體][sg-scope-semantics]的規則。
- OrcaPen：一個 cell 的 [`component_semantics` 紀錄][op-semantics-record]，以及 [SCGSim 從 cell 讀取什麼](../simulation/layouts-for-simulation.qmd)。
- GSim 0.12.0：[Palace 問題類型][gs-problem-types]與它寫出的[區域輸出][gs-domains]。
- QPDK 0.4.4：它的[模擬途徑][qp-simulation]與[電磁模擬範例][qp-readme-solvers]。

## 每塊模擬金屬都能追回版圖 {#metal-source}

**我們需要什麼。** 電容或模態看起來不對時，我們要知道模型裡每塊金屬來自哪個 cell、哪項宣告與哪個畫出的多邊形。兩個相碰但屬於不同 Net 的導體必須回報為短路，而不是合併成一個導體。

**現有工具在哪裡做不到。** GSim 0.12.0 的網格產生器為每個導體層建立一個物理群組。當端點選取 net 時，它把每個群組依 net 拆開，命名為 `<old name>@<net name>`（[原始碼][gs-net-groups]）。這些 net 是從幾何找出來的：同一層上重疊或共用邊的圖形，或由通孔連起來的圖形，就算同一個 net（[原始碼][gs-nets]）。因此一個網格群組指出的是一個層與一個推測出的 net，而不是金屬來自哪個 cell 或哪項宣告。

**OrcaPen 怎麼做。** OrcaPen 的每個模擬用 cell 都在 `component_semantics` 宣告導體區域，每個區域有一個局部 ID 與一個選取其多邊形的點。`add_net_ports` 在這個點上標出每個宣告的導體，讓 KLayout 顯示每個多邊形是哪個導體（[Net 連接埠](../simulation/ports-nets-lumped-elements.qmd#net-ports)）。接著 SCGSim：

- 把每個導體命名為一個 Entity（實體），ID 是 cell 在組合裡的位置加上局部 ID，例如 `chip/q0/PAD`，並一併保留 occurrence 路徑與局部 ID；
- 為它建出的每個多邊形記錄 GDS 的 layer 與 datatype，以及它合併了哪些畫出的多邊形（索引）；
- 從不因為圖形相碰就推斷 Net：Net 由使用者宣告，不同 Net 的兩個導體相碰就是短路；
- 在 3D 模型旁寫出 sidecar 檔，記錄每個面與體來自哪個 Entity、Net 與 band，以及模型的每條邊沿著哪條畫出的邊。

`summarize_geometry_input` 會在產生網格之前列出每個導體的 Entity、occurrence 與 Net。

SCGSim 的公開文件定義了 Entity ID、Net 與 sidecar。逐一多邊形的紀錄（多邊形、環與邊的編號，以及來源多邊形索引）則寫在它的原始碼與 sidecar schema 裡，下方以鎖定版本連結。

**證據。**

- SCGSim 文件：[Entity ID 與宣告的 Net][sg-plan-calls]、[sidecar][sg-sidecar-term]，以及[來源摘要][sg-inspect-source]。
- SCGSim 原始碼：[Entity ID 與其來源中繼資料][sg-entity-id]、[GDS 多邊形紀錄][sg-polygon-record]，以及 [sidecar 的 prism 與來源曲線紀錄][sg-sidecar-records]。
- SCGSim 測試：[模型的每條邊都追得到來源曲線，每個面都追得到它的 Entity][sg-test-lineage]；[實際 Entity 的來源層與 occurrence 有被記錄][sg-test-occurrence]。
- OrcaPen：[`add_net_ports`][op-net-ports] 與它的[測試][op-net-ports-test]。

## 多晶粒覆晶堆疊由同一個 builder 產生 {#stack-builder}

**我們需要什麼。** 兩到十一顆晶粒的堆疊，每個晶粒表面都有 M1 至 M4、空橋支柱與橋面，晶粒之間有銦凸塊與凸塊下金屬。改變一個厚度或間隙時，上方每個層級都要跟著移動，而且每個層級的物理描述都要與它的位置一致。若某個表面的金屬伸進對面晶粒的基板，就必須拒絕：SCGSim 不會把對面基板裡的導體回報為錯誤，這樣的堆疊會模擬出看似合理卻錯誤的幾何（[原始碼][op-gap-check]）。

**現有工具在哪裡做不到。**

- GDSFactory 的 `LayerStack` 是由 `LayerLevel` 組成的字典，每個層級各自設定 `zmin` 與 `thickness`；它的驗證檢查層的型別與衍生層，不檢查層級之間的間距（[`LayerLevel`][gf-layer-level]、[驗證][gf-validators]、[`LayerStack`][gf-layer-stack]）。
- GDSFactory 的量子 PDK QPDK 0.4.4 定義了覆晶上晶片的金屬層 `M2_DRAW`（[圖層][qp-flip-layers]），它的覆晶 transmon `flipmon` 也畫在這一層上（[cell][qp-transmon]）。它預設的 `get_layer_stack()` 沒有為這一層放入任何層級（[堆疊][qp-stack]）；它的雙晶片 `LAYER_STACK_FLIP_CHIP` 有，`M2` 在 `zmin=10.0`、上晶片基板在 `zmin=10.2`，每個高度各自寫成數字，而不是由同一個間隙推出（[覆晶堆疊][qp-flip-stack]）。
- Qiskit Metal 0.10.2 以 `DesignFlipChip` 表示兩顆晶片，間隙要在 `center_z` 手動設定（[原始碼][qm-flipchip]）；或在 `MultiPlanar` 從 CSV 讀入每層的 `thickness` 與 `z_coord`，它的處理程式檢查的是每層的 datatype 有沒有重複（[欄位][qm-ls-columns]、[檢查][qm-ls-unique]）。
- KQCircuits 4.9.20 由 `face_stack`、`substrate_height` 與 `chip_distance` 推出基板與真空區（[原始碼][kq-sim-stack]），但這是給它自己的 KLayout 模擬物件使用，不是 GDSFactory 的 `LayerStack`。

**OrcaPen 怎麼做。** `get_layer_stack(dies, overrides=...)` 從同一組標稱常數建出 D0 到 D(dies − 1)，最多到 D10。override 可以改變厚度、間距或一對晶粒之間的間隙；builder 會移動上方每個層級，並依每個層級自己的位置算出它的物理區間與尺寸。回傳之前，它會拒絕 M2 至 M4 或空橋伸過對面基板的表面。

**證據。**

- 原始碼：[標稱常數][op-constants]、[builder][op-get-stack]、[從每個層級取得的物理資訊][op-physical-layer]，以及[間隙檢查][op-gap-check]。
- 測試：[物理資訊與每個層級一致][op-test-facts]、[M1 的 override 會移動上方每個層級][op-test-m1]、[基板與間隙的 override 會移動上層晶粒][op-test-gap]、[十一顆晶粒建出 D0 到 D10][op-test-eleven]、[表面金屬伸過對面基板是錯誤][op-test-metal-past]，以及[空橋伸過對面基板是錯誤][op-test-airbridge-past]。
- 文件：[調整厚度、間距與晶粒間隙](../start/layers.qmd#change-thicknesses-spacings-and-gaps)，以及[覆晶堆疊維持金屬面間距](../simulation/tools/layer-stack-overrides.qmd#flip-chip-stacks-keep-the-metal-face-gap)。

## 畫圖時就執行 Simulation DRC {#simulation-drc}

**我們需要什麼。** 在畫 cell 的同時就知道它能不能建成模擬模型並產生網格，而不是等到花了一次求解的時間才發現。

**現有工具在哪裡做不到。** GSim 0.12.0 會檢查模擬是否設定完成，也就是有沒有 component、堆疊與連接埠（[`validate_config`][gs-validate-config]），並在網格產生之後檢查網格：在 `mesh()` 執行之前，`validate_mesh` 會回報錯誤（[原始碼][gs-validate-mesh]）。QPDK 0.4.4 為它透過 GSim 設定的 Palace 執行加上兩項檢查：在版圖上，檢查集總連接埠的 sheet 兩端接到兩個不同的導體（[`verify_lumped_port_sheet`][qp-port-sheet]）；在網格裡，檢查每個集總連接埠都接到金屬（[`verify_port_connectivity`][qp-port-mesh]）。

**OrcaPen 怎麼做。** `check_simulation_drc(component)` 把 cell 交給 SCGSim 的 `simulation_drc`，使用能容納其語意所列層級的最小 PDK 堆疊，加上 PDK 材料、MA、MS、SA 薄膜與真空區。這項檢查建出模擬實際會建的 3D 模型，找出網格產生器無法處理的地方，不產生網格也不求解，並指出每個問題的物件、層與位置。`small_airbridge_chip` 等 cell 模組的結尾是一個固定的 `__main__` 區塊，會預覽 cell，打開一個開關就執行這項檢查。有一項測試會檢查這個區塊的形式，並在新的行程中執行它；`simulation-drc` CI job 會在每個 PR 執行這項測試，以及公開模擬用 cell 的 Simulation DRC 測試。

**證據。**

- 原始碼：[`check_simulation_drc`][op-check-drc] 與一個[固定的 `__main__` 區塊][op-main-block]；SCGSim 的 [`simulation_drc`][sg-sim-drc]。
- 測試：[區塊符合固定形式][op-test-main-form]、[在新的行程中預覽][op-test-main-preview]、[它建出的 cell 通過 Simulation DRC][op-test-main-drc]、[十個公開模擬用 cell 在本徵模態與靜電模擬都通過][op-test-sim-drc]，以及[宣告的 Net 相碰就是短路][op-test-short]。
- CI：[`simulation-drc` job][op-ci-sim-drc]。
- 文件：[檢查版圖：Simulation DRC](../simulation/check-layout.qmd)。

## 相關頁面 {#related}

- [PDK 與模擬職責](pdk-responsibilities.md)：OrcaPen、SCGSim 與使用套件的設計專案各自負責什麼。
- [為什麼自行開發 SCGSim](https://github.com/NCUPHY-LTLab/scgsim/blob/v4.5.0/zh-TW/docs/start/why-scgsim.qmd)：同一個問題，問的是與 OrcaPen 搭配的模擬套件。
- [SCGSim 文件](https://ncuphy-ltlab.github.io/scgsim/)。

[op-pyproject]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/44da2a4a2287164b622841d641be0180bccf96c7/pyproject.toml#L25-L59
[op-constants]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/44da2a4a2287164b622841d641be0180bccf96c7/orcapen_sc_pdk/tech.py#L606-L629
[op-gap-check]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/44da2a4a2287164b622841d641be0180bccf96c7/orcapen_sc_pdk/tech.py#L892-L924
[op-physical-layer]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/44da2a4a2287164b622841d641be0180bccf96c7/orcapen_sc_pdk/tech.py#L1027-L1063
[op-get-stack]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/44da2a4a2287164b622841d641be0180bccf96c7/orcapen_sc_pdk/tech.py#L1477-L1502
[op-test-facts]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/44da2a4a2287164b622841d641be0180bccf96c7/tests/test_layer_numbering.py#L276
[op-test-m1]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/44da2a4a2287164b622841d641be0180bccf96c7/tests/test_layer_numbering.py#L344
[op-test-gap]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/44da2a4a2287164b622841d641be0180bccf96c7/tests/test_layer_numbering.py#L389
[op-test-eleven]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/44da2a4a2287164b622841d641be0180bccf96c7/tests/test_layer_numbering.py#L405
[op-test-metal-past]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/44da2a4a2287164b622841d641be0180bccf96c7/tests/test_layer_numbering.py#L432
[op-test-airbridge-past]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/44da2a4a2287164b622841d641be0180bccf96c7/tests/test_layer_numbering.py#L482
[op-semantics-record]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/44da2a4a2287164b622841d641be0180bccf96c7/orcapen_sc_pdk/cells/simulation/small_airbridge_chip.py#L147-L165
[op-net-ports]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/44da2a4a2287164b622841d641be0180bccf96c7/orcapen_sc_pdk/port_operations.py#L134-L160
[op-net-ports-test]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/44da2a4a2287164b622841d641be0180bccf96c7/tests/test_net_ports.py#L64
[op-check-drc]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/44da2a4a2287164b622841d641be0180bccf96c7/orcapen_sc_pdk/checks.py#L39-L84
[op-main-block]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/44da2a4a2287164b622841d641be0180bccf96c7/orcapen_sc_pdk/cells/simulation/small_airbridge_chip.py#L174-L186
[op-test-main-form]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/44da2a4a2287164b622841d641be0180bccf96c7/tests/test_cell_main_blocks.py#L162
[op-test-main-preview]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/44da2a4a2287164b622841d641be0180bccf96c7/tests/test_cell_main_blocks.py#L178
[op-test-main-drc]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/44da2a4a2287164b622841d641be0180bccf96c7/tests/test_cell_main_blocks.py#L185
[op-test-sim-drc]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/44da2a4a2287164b622841d641be0180bccf96c7/tests/test_simulation_drc.py#L71-L78
[op-test-short]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/44da2a4a2287164b622841d641be0180bccf96c7/tests/test_simulation_drc.py#L131
[op-ci-sim-drc]: https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/blob/44da2a4a2287164b622841d641be0180bccf96c7/.github/workflows/simulation-checks.yml#L3-L49

[sg-calc-table]: https://github.com/NCUPHY-LTLab/scgsim/blob/1647395e7dbd8277ddbee5d5da9fb8521dbbbbc1/docs/reference/supported-calculations.qmd#L17-L25
[sg-same-model]: https://github.com/NCUPHY-LTLab/scgsim/blob/1647395e7dbd8277ddbee5d5da9fb8521dbbbbc1/docs/reference/supported-calculations.qmd#L29-L32
[sg-surface-epr-req]: https://github.com/NCUPHY-LTLab/scgsim/blob/1647395e7dbd8277ddbee5d5da9fb8521dbbbbc1/docs/reference/supported-calculations.qmd#L44-L50
[sg-not-available]: https://github.com/NCUPHY-LTLab/scgsim/blob/1647395e7dbd8277ddbee5d5da9fb8521dbbbbc1/docs/reference/supported-calculations.qmd#L75-L82
[sg-epr-concept]: https://github.com/NCUPHY-LTLab/scgsim/blob/1647395e7dbd8277ddbee5d5da9fb8521dbbbbc1/docs/concepts/surface-epr.qmd#L14-L17
[sg-epr-interfaces]: https://github.com/NCUPHY-LTLab/scgsim/blob/1647395e7dbd8277ddbee5d5da9fb8521dbbbbc1/docs/concepts/surface-epr.qmd#L69-L79
[sg-surface-epr-src]: https://github.com/NCUPHY-LTLab/scgsim/blob/1647395e7dbd8277ddbee5d5da9fb8521dbbbbc1/src/scgsim/palace/config/surface_epr.py#L29
[sg-hfss-epr]: https://github.com/NCUPHY-LTLab/scgsim/blob/1647395e7dbd8277ddbee5d5da9fb8521dbbbbc1/src/scgsim/aedt/eigenmode.py#L149
[sg-upstream]: https://github.com/NCUPHY-LTLab/scgsim/blob/1647395e7dbd8277ddbee5d5da9fb8521dbbbbc1/docs/contribute/goals-and-upstream.qmd#L11-L23
[sg-scope-semantics]: https://github.com/NCUPHY-LTLab/scgsim/blob/1647395e7dbd8277ddbee5d5da9fb8521dbbbbc1/docs/reference/supported-scope.qmd#L172
[sg-plan-calls]: https://github.com/NCUPHY-LTLab/scgsim/blob/1647395e7dbd8277ddbee5d5da9fb8521dbbbbc1/docs/reference/specs/geometry-plan.qmd#L43-L46
[sg-sidecar-term]: https://github.com/NCUPHY-LTLab/scgsim/blob/1647395e7dbd8277ddbee5d5da9fb8521dbbbbc1/docs/reference/terms-and-units.qmd#L68-L69
[sg-inspect-source]: https://github.com/NCUPHY-LTLab/scgsim/blob/1647395e7dbd8277ddbee5d5da9fb8521dbbbbc1/docs/guides/inspect-the-source.qmd#L11-L39
[sg-entity-id]: https://github.com/NCUPHY-LTLab/scgsim/blob/1647395e7dbd8277ddbee5d5da9fb8521dbbbbc1/src/scgsim/geometry/source/plan_assembly.py#L445-L474
[sg-polygon-record]: https://github.com/NCUPHY-LTLab/scgsim/blob/1647395e7dbd8277ddbee5d5da9fb8521dbbbbc1/src/scgsim/geometry/source/occurrence.py#L257-L283
[sg-sidecar-records]: https://github.com/NCUPHY-LTLab/scgsim/blob/1647395e7dbd8277ddbee5d5da9fb8521dbbbbc1/src/scgsim/contracts/sgb_sidecar/records.py#L260-L293
[sg-test-lineage]: https://github.com/NCUPHY-LTLab/scgsim/blob/1647395e7dbd8277ddbee5d5da9fb8521dbbbbc1/tests/test_sgb_sidecar.py#L481
[sg-test-occurrence]: https://github.com/NCUPHY-LTLab/scgsim/blob/1647395e7dbd8277ddbee5d5da9fb8521dbbbbc1/tests/test_sgb_priority.py#L165
[sg-sim-drc]: https://github.com/NCUPHY-LTLab/scgsim/blob/1647395e7dbd8277ddbee5d5da9fb8521dbbbbc1/src/scgsim/palace/simulation/core.py#L415-L445

[gf-tag]: https://github.com/gdsfactory/gdsfactory/releases/tag/v9.51.0
[gf-layer-level]: https://github.com/gdsfactory/gdsfactory/blob/v9.51.0/gdsfactory/technology/layer_stack.py#L325-L392
[gf-validators]: https://github.com/gdsfactory/gdsfactory/blob/v9.51.0/gdsfactory/technology/layer_stack.py#L398-L433
[gf-layer-stack]: https://github.com/gdsfactory/gdsfactory/blob/v9.51.0/gdsfactory/technology/layer_stack.py#L446-L455

[qp-tag]: https://github.com/gdsfactory/quantum-rf-pdk/releases/tag/v0.4.4
[qp-flip-layers]: https://github.com/gdsfactory/quantum-rf-pdk/blob/v0.4.4/qpdk/tech.py#L48-L58
[qp-transmon]: https://github.com/gdsfactory/quantum-rf-pdk/blob/v0.4.4/qpdk/cells/transmon.py#L244-L252
[qp-stack]: https://github.com/gdsfactory/quantum-rf-pdk/blob/v0.4.4/qpdk/tech.py#L178-L306
[qp-flip-stack]: https://github.com/gdsfactory/quantum-rf-pdk/blob/v0.4.4/qpdk/tech.py#L677-L715
[qp-readme-solvers]: https://github.com/gdsfactory/quantum-rf-pdk/blob/v0.4.4/README.md?plain=1#L169-L185
[qp-simulation]: https://github.com/gdsfactory/quantum-rf-pdk/blob/v0.4.4/qpdk/simulation/__init__.py#L1-L37
[qp-notebooks]: https://github.com/gdsfactory/quantum-rf-pdk/tree/v0.4.4/notebooks/src
[qp-epr-notebook]: https://github.com/gdsfactory/quantum-rf-pdk/blob/v0.4.4/notebooks/src/palace_batched_qubit_optimization.py#L430-L469
[qp-port-sheet]: https://github.com/gdsfactory/quantum-rf-pdk/blob/v0.4.4/qpdk/simulation/palace_run.py#L150-L175
[qp-port-mesh]: https://github.com/gdsfactory/quantum-rf-pdk/blob/v0.4.4/qpdk/simulation/palace_run.py#L276-L289

[gs-pypi]: https://pypi.org/project/gsim/0.12.0/
[gs-tag]: https://github.com/doplaydo/gsim-legacy/tree/0.12.0
[gs-docs]: https://doplaydo.github.io/gsim-legacy/
[gs-modules]: https://github.com/doplaydo/gsim-legacy/tree/0.12.0/src/gsim
[gs-readme-overview]: https://github.com/doplaydo/gsim-legacy/blob/0.12.0/README.md?plain=1#L11-L12
[gs-readme-solvers]: https://github.com/doplaydo/gsim-legacy/blob/0.12.0/README.md?plain=1#L15-L22
[gs-pyproject]: https://github.com/doplaydo/gsim-legacy/blob/0.12.0/pyproject.toml#L16
[gs-problem-types]: https://github.com/doplaydo/gsim-legacy/blob/0.12.0/src/gsim/palace/mesh/config_generator.py#L823-L830
[gs-domains]: https://github.com/doplaydo/gsim-legacy/blob/0.12.0/src/gsim/palace/mesh/config_generator.py#L962-L965
[gs-domain-energy]: https://github.com/doplaydo/gsim-legacy/blob/0.12.0/src/gsim/palace/postprocessing.py#L12-L18
[gs-tcad]: https://github.com/doplaydo/gsim-legacy/blob/0.12.0/src/gsim/tcad/__init__.py#L1-L9
[gs-epr-notebook]: https://github.com/doplaydo/gsim-legacy/blob/0.12.0/nbs/palace_qpdk_filled_qubit_test_chip.ipynb
[gs-net-groups]: https://github.com/doplaydo/gsim-legacy/blob/0.12.0/src/gsim/palace/mesh/net_groups.py#L1-L16
[gs-nets]: https://github.com/doplaydo/gsim-legacy/blob/0.12.0/src/gsim/palace/mesh/nets.py#L1-L11
[gs-validate-config]: https://github.com/doplaydo/gsim-legacy/blob/0.12.0/src/gsim/palace/base.py#L1673-L1709
[gs-validate-mesh]: https://github.com/doplaydo/gsim-legacy/blob/0.12.0/src/gsim/palace/mesh/validation.py#L584-L592
[gdsfp-pypi]: https://pypi.org/project/gdsfactoryplus/2.4.622/

[qm-pypi]: https://pypi.org/project/quantum-metal/0.10.2/
[qm-qcomponent]: https://github.com/qiskit-community/qiskit-metal/blob/v0.10.2/src/qiskit_metal/qlibrary/core/base.py#L64-L80
[qm-flipchip]: https://github.com/qiskit-community/qiskit-metal/blob/v0.10.2/src/qiskit_metal/designs/design_flipchip.py#L28-L40
[qm-ls-columns]: https://github.com/qiskit-community/qiskit-metal/blob/v0.10.2/src/qiskit_metal/toolbox_metal/layer_stack_handler.py#L20-L28
[qm-ls-unique]: https://github.com/qiskit-community/qiskit-metal/blob/v0.10.2/src/qiskit_metal/toolbox_metal/layer_stack_handler.py#L228-L247
[qm-renderers]: https://github.com/qiskit-community/qiskit-metal/tree/v0.10.2/src/qiskit_metal/renderers
[qm-readme-fem]: https://github.com/qiskit-community/qiskit-metal/blob/v0.10.2/README.md?plain=1#L34
[qm-readme-drc]: https://github.com/qiskit-community/qiskit-metal/blob/v0.10.2/README.md?plain=1#L35
[qm-problem-validate]: https://github.com/qiskit-community/qiskit-metal/blob/v0.10.2/src/qiskit_metal/analyses/simulation/problem.py#L807-L814
[qm-check-backend]: https://github.com/qiskit-community/qiskit-metal/blob/v0.10.2/src/qiskit_metal/analyses/core/simulation.py#L166-L185
[qm-epr]: https://github.com/qiskit-community/qiskit-metal/blob/v0.10.2/src/qiskit_metal/analyses/quantization/energy_participation_ratio.py#L22-L38

[kq-tag]: https://github.com/iqm-finland/KQCircuits/tree/v4.9.20
[kq-readme]: https://github.com/iqm-finland/KQCircuits/blob/v4.9.20/README.rst?plain=1#L7-L8
[kq-sim-tools]: https://github.com/iqm-finland/KQCircuits/blob/v4.9.20/docs/user_guide/simulations.rst?plain=1#L4-L8
[kq-epr]: https://github.com/iqm-finland/KQCircuits/blob/v4.9.20/docs/user_guide/simulation/simulation_features.rst?plain=1#L78-L94
[kq-sim-stack]: https://github.com/iqm-finland/KQCircuits/blob/v4.9.20/klayout_package/python/kqcircuits/simulations/simulation.py#L50-L72
[kq-validate]: https://github.com/iqm-finland/KQCircuits/blob/v4.9.20/klayout_package/python/kqcircuits/simulations/export/simulation_validate.py#L39-L40
