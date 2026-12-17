# 曲線取樣（Curve sampling）

使用同一個 OrcaPen 元件，依用途選擇製程或模擬的曲線點數。每個 cell 都以一般參數 `curve_sampling` 接收設定，再明確傳給巢狀元件；這個參數因此是元件快取（cell cache）身分的一部分，也能被 GDSFactory+ 辨識。

## 選擇設定

中央入口是 `orcapen_sc_pdk/curve_sampling.py`。專案可在自己的設定檔保存一組數值，建立元件時以 `curve_sampling=` 傳入，無須複製 PDK 元件。

| 設定檔（profile） | 完整圓的基準線段數 | 預設用途 |
| --- | ---: | --- |
| `fabrication` | 256 | 預設製程版圖 |
| `simulation` | 依直徑選擇 16、24 或 32 | 模擬幾何候選 |

`simulation` 依每一個圓形邊界的直徑 D 分級；圓弧使用對應完整圓的直徑，並按角度分配線段。

| 直徑 D（µm） | 完整圓基準線段數 |
| --- | ---: |
| D < 20 | 16 |
| 20 ≤ D < 100 | 24 |
| D ≥ 100 | 32 |

W6/G7 圓頭金屬的直徑為 6 µm，因此半圓使用 8 段、9 個頂點；外圈開口的名義直徑為 20 µm，使用 12 段、13 個頂點。開口保留原本的多邊形偏移（polygon offset）形狀，不是重新擬合的理想圓。圓頭與圓角矩形的金屬及開口各自按半徑選級距；明確指定局部點數時仍沿用指定值。

⚠️ 模擬效果尚待驗證；目前依 Human 肉眼判斷，預期不致對網格生成（meshing）造成過多負擔。

```python
from orcapen_sc_pdk import activate
from orcapen_sc_pdk.cells import grounded_circular_pad_qubit_coupon

activate()

coarse = grounded_circular_pad_qubit_coupon(outer_radius_um=100, curve_sampling="simulation")
fine = grounded_circular_pad_qubit_coupon(outer_radius_um=100)  # 預設為 "fabrication"

print(coarse.info["curve_sampling"])
```

同一個程序切換設定時，不必清除快取。再選回相同參數與取樣設定，會重用該設定的快取元件。也可用 `PDK.get_component("grounded_circular_pad_qubit_coupon", curve_sampling="simulation")` 依名稱建立。

## 覆寫與重現

每個 OrcaPen cell 都接受 `curve_sampling`，值可以是設定檔名稱 `"fabrication"`、`"simulation"`，或 `(點數, 最大弦高誤差)`；未指定時使用製程預設。元件會把收到的設定明確傳給其子元件與曲線 helper。自行撰寫的 cell 若呼叫 OrcaPen cell，也請把自己的 `curve_sampling` 傳下去，否則子元件會使用製程預設。

```python
# 固定完整圓 64 段。
component = grounded_circular_pad_qubit_coupon(
    outer_radius_um=100,
    curve_sampling=(64, None),
)
```

點數須為至少 4 的四倍數，使圓在四個軸向都有頂點。數字指布林運算前完整圓不重複的頂點／線段數；資料庫單位（DBU）量化可能合併頂點，布林交點則可能增加頂點。

分享設定時，一併記錄 PDK 的來源提交（source commit）、元件參數、取樣 tuple、明確的局部覆寫，以及匯出 GDS 的雜湊。`component.info["curve_sampling"]` 記錄的是基準設定；依直徑分級時，`points_per_circle` 為 `None`，級距記錄在 `diameter_tiers_um`。實際多邊形頂點數應由產出的 GDS 讀回。

## 依半徑增加點數

tuple 的第二欄可指定理想圓內接多邊形的最大弦高誤差（sagitta），單位為 µm。例如 `(32, 0.05)` 表示至少 32 段，必要時依半徑增加點數。`0.05` 只是呼叫格式示例，請依自己的幾何需求選值。

對半徑 (R\) 與完整圓線段數 (N\)，弦高為 (e=R[1-\cos(\pi/N)]\)。實作使用等價且較穩定的反三角公式求點數，再向上取四的倍數。

```python
from orcapen_sc_pdk.curve_sampling import circle_segments

settings = (32, 0.05)
print(circle_segments(radius=350, sampling=settings))
```

直徑 700 µm 的理想圓，32 段的弦高約 1.685 µm，256 段約 0.02635 µm。這個計算適用於量化前的理想圓；點數不是求解精度或製程公差的保證。

## 弦長下限

中央取樣讓每條弦至少 2√2 個格點（2.83 nm）長。弦的兩端捨入到 1 nm 格點時，弦在每個座標方向上的跨距改變不到一個格點，所以畫出的邊都不短於 2 nm 的機械下限（[#62](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/issues/62)、[#117](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/issues/117)）。

- 小半徑改用較少的點，仍是四的倍數：製程設定在半徑小於約 0.115 µm 時少於 256 段。一般半徑的點數與幾何形狀不變。
- 半徑小於 2 個格點的圓畫不出符合下限的弦，會被拒絕。
- 圓弧不會因為向上取整而得到比下限更短的弦。這個下限優先於最大弦高誤差；會衝突的弦高本來就小於一個格點。
- Bend 的最內側邊（截面最寬區段在彎曲內側的外緣）在彎曲最緊處也要符合下限。GDSFactory 以斜接（mitre）方式偏移中心線，點數越少，內側邊切得越深，所以太緊的 bend 會被拒絕，而不是減少點數。例如 `cpw_6_7_6` 的截面離中心線 9.5 µm：製程取樣下，圓弧 bend 的半徑要至少 9.616 µm，Euler bend 的有效半徑要至少 13.67 µm；模擬取樣的點數較少，分別要至少 9.694 µm 與 14.972 µm。

## 涵蓋範圍與局部覆寫

| 幾何路徑 | 取樣方式 |
| --- | --- |
| 圓、完整圓環、Kosen arm-head、TSV 圓形邊界 | 中央完整圓點數；圓環的內外半徑分別套用相同規則 |
| 圓弧、圓弧 bend | 按角度分配線段數，包含兩個端點；bend 的最內側邊也符合弦長下限 |
| IDC 圓角、圓頭金屬、圓角矩形 | 按實際半徑及角度取樣，保留切面與端點 |
| Euler path／bend | 將中央設定換算成 GDSFactory 的 `npoints` 預算；GDSFactory 另行分配 Euler／圓弧段，因此最終點數不同；bend 的最內側邊也符合弦長下限 |
| 八方向路由 | 中央角度步距；既有 Euler 積分保留額外細分 |
| 插值樣條與 B-spline | 保留原本的 `samples_per_span`，完整圓點數不定義任意樣條的誤差 |

既有明確指定的 `npoints`、`angular_step`、`bend_npoints`、`n_cap_points`、`n_corner_points` 或路由角度步距，優先於中央規則。使用外部自訂 bend 時，請由該 bend 提供自己的取樣設定與長度契約。

GDSFactory 的 bend `info["length"]` 仍保留離散中心線長度；PDK 的 `design_length_um` 是解析設計長度。Resonator 與 Purcell 的長度配置採用設計長度，避免因取樣點數改變而移動端點。Purcell 沿用原有一個 DBU 的長度比較，改以整數格點運算，DBU 本身不變。

既有 GDS 不會因切換設定而改變。要產生另一種解析度，請由相同元件參數重新建立並另外匯出。
