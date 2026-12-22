---
title: "PDK 與模擬職責"
sidebar: development
---

OrcaPen 定義可重複使用的公開製程輸入與來源佈局，也包括可以公開的元件。SCGSim 解讀這些輸入以進行模擬；使用套件的設計專案保存它私有的元件，以及跟著這些元件的選擇。

| OrcaPen | SCGSim | 使用套件的設計專案 |
| --- | --- | --- |
| 材料、圖層、實體堆疊、橫截面、可重複使用元件、來源標註，以及可以公開的元件 | 幾何解讀、後端指派、網格生成、求解器交接與結果 | 私有的元件：它們的尺寸、組裝、最終網路、參考導體與激發條件，建立在 OrcaPen 的材料、圖層、堆疊與橫截面上 |

元件放在哪裡，看的是它能不能公開，不是它有沒有定下尺寸、組裝或網路。可以公開的元件，即使這些都定下了，也放在 OrcaPen，例如：

- 開發與測試工具用的元件，例如改編自 Kosen 等人的[圓盤覆晶量子位元](../public-pdk-examples/components/disk_flip_chip_qubit.qmd)，或 CPW 測試晶片；
- 研究議題用的元件，例如[靜電對本徵模態](../simulation/electrostatic-eigenmode-surface-participation.qmd)的比較；
- 與外部合作時共用的元件。

PDK 輸入請見[圖層與堆疊](../start/layers.qmd)及[材料與介面](../start/materials.qmd)；教學請見[模擬](../notebooks.qmd)；套件關係請見[工作區與相關套件](ecosystem-workspace.md)。

請將私有裝置幾何、參數、佈局與模擬紀錄保存在使用套件的設計儲存庫。[QPDK](https://github.com/gdsfactory/quantum-rf-pdk)是外部參考與範例來源，不是 OrcaPen 語意或 SCGSim 執行環境的依據。
