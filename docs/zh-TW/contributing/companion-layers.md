---
title: "伴隨圖層出自同一來源"
sidebar: development
page-navigation: true
---

本 PDK 中的導體最多以三個圖層描述：你繪製的金屬（`DRAW`）、在接地面上清出它周圍空間的接地光罩（`GROUND_MASK`），以及移除金屬處的蝕刻（`ETCH`）。製程堆疊由蝕刻推導金屬，即整個區域減去 `ETCH − DRAW`。SCGSim 由光罩推導金屬，即接地面減去 `GROUND_MASK`，再加上繪製的走線。兩種推導必須得到相同的金屬。圖層清單請見[圖層](../start/layers.qmd)。

以 `uv run pytest tests/test_docs_construction_examples.py -k companion-layers` 執行本頁範例。範例依序執行，共用以下設定。

```python
import gdsfactory as gf
from orcapen_sc_pdk import activate
from orcapen_sc_pdk.helpers.layout import add_etch_for_component
from orcapen_sc_pdk.tech import LAYER

activate()
DRAW, MASK, ETCH = LAYER.D0_TOP_M1_DRAW, LAYER.D0_TOP_GROUND_MASK, LAYER.D0_TOP_M1_ETCH


def box(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def metal_mismatch(component):
    """Where the etch-derived metal and the mask-derived metal disagree, in DBU."""
    draw = component.get_region(DRAW, merge=True)
    etch = component.get_region(ETCH, merge=True)
    mask = component.get_region(MASK, merge=True)
    plane = gf.kdb.Region(component.dbbox().to_itype(component.kcl.dbu))
    metal_from_etch = plane - (etch - draw)  # fabrication stack: domain − (ETCH − DRAW)
    metal_from_mask = (plane - mask) + draw  # SCGSim: plane − GROUND_MASK, plus the drawn traces
    return metal_from_etch ^ metal_from_mask
```

## R13. 由與金屬一起繪製的光罩推導蝕刻 {#r13}

**規則。** 以 `add_etch_for_component` 推導蝕刻，它由與金屬一起繪製的光罩設定 `ETCH = GROUND_MASK − DRAW`。

- 以與金屬相同的錨點與尺寸繪製接地光罩；錨點是兩個形狀共同量測起點的具名點，例如 port 的中心或某個角。
- 把每個清空區域（例如切割道）都放進光罩。

手繪的蝕刻是第三份獨立的描述，沒有任何東西讓它與光罩保持一致。`sample_small_airbridge_chip` 在蝕刻圖層上有一個 2300 × 1000 µm 的切割框，接地光罩上卻沒有，兩種推導因此相差約 320,000 µm²（[#58](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/issues/58)，A6，於 [#61](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/pull/61) 修正）。對佈線而言，GDSFactory 的 cross-section 會由同一條路徑畫出金屬與它的光罩；請見[橫截面](../public-pdk-examples/cross-sections.qmd)。

![**問題。** 每個圖層一個面板：`DRAW` 上的焊墊、`GROUND_MASK` 上的淨空區，以及手繪的 `ETCH`，其中還有一個光罩沒有的切割框。最後一個面板以紅色標出由蝕刻推導與由光罩推導的金屬不一致之處：整個切割框。](../_static/images/contributing/zh-TW/r13-problem.svg)

![**結果。** 同樣的面板，切割框畫在 `GROUND_MASK` 上，蝕刻由光罩與金屬推導：兩種推導處處一致。](../_static/images/contributing/zh-TW/r13-result.svg)

```python
PAD, CLEARANCE = (-50, -10, 50, 10), (-70, -30, 70, 30)


def frame():
    """A 10 µm dicing street around a 200 × 100 µm chip, as one region."""
    c = gf.Component()
    c.add_polygon(box(-100, -50, 100, 50), layer=MASK)
    outer = c.get_region(MASK)
    return outer - outer.sized(-gf.kcl.to_dbu(10))


def chip_with_hand_drawn_etch():  # don't: the frame is only on the etch
    c = gf.Component()
    c.add_polygon(box(*PAD), layer=DRAW)
    c.add_polygon(box(*CLEARANCE), layer=MASK)
    clearance_etch = gf.kdb.Region(gf.kdb.DBox(*CLEARANCE).to_itype(gf.kcl.dbu))
    c.add_polygon(clearance_etch - c.get_region(DRAW), layer=ETCH)
    c.add_polygon(frame(), layer=ETCH)
    return c


def chip_with_derived_etch():  # do: the frame is on the mask, the etch is derived
    c = gf.Component()
    c.add_polygon(box(*PAD), layer=DRAW)
    c.add_polygon(box(*CLEARANCE), layer=MASK)
    c.add_polygon(frame(), layer=MASK)
    return add_etch_for_component(c, draw_layer=DRAW, mask_layer=MASK, etch_layer=ETCH)


assert round(metal_mismatch(chip_with_hand_drawn_etch()).area() * gf.kcl.dbu**2) == 5600  # the frame
assert metal_mismatch(chip_with_derived_etch()).is_empty()
```

**如何檢查。** 在 cell 的測試中，於 cell 的範圍內計算兩種推導，並斷言它們的 XOR 為空，就像上面的 `metal_mismatch`，以及 `tests/test_idc_airbridge_geometry.py` 對 airbridge 晶片所做的那樣。

## R19. 不畫接地，讓 PDK 配方由 die 與遮罩產生 {#r19}

**規則。** 在模擬 cell 中畫出 die 與接地光罩，以一筆沒有幾何的紀錄宣告接地，`DRAW` 上只畫不是接地的導體。

SCGSim 以 PDK 配方產生一個表面的接地：die 減去該表面的 `GROUND_MASK`。它只透過紀錄讀取繪製的金屬，因此畫在 `DRAW` 上的接地若沒有紀錄讀取，模擬會把它略過；若有紀錄讀取，它就是疊在配方接地上的第二個接地，Simulation DRC 會拒絕這個重疊。

- 在 `D{n}_SUBSTRATE_AREA` 上畫 die，並讓該表面的圖形都在 die 裡。單獨檢查的 cell，接地面是它的外框；放進父 cell 的子 cell，接地面是它自己畫的 die。
- 把不要接地的地方都畫在該表面的 `GROUND_MASK` 上。遮罩要蓋住每個導體和它的間隙：CPW 的遮罩是訊號線加兩側間隙的整個開口。
- 每個表面宣告一次接地，不帶幾何：`{"semantic_id": "GROUND", "level": "D0_TOP_M1", "gds_layer": LAYER.D0_TOP_GROUND_MASK}`。接地即使分成幾塊（例如 CPW 的兩側），仍是這一個 Entity。
- 訊號線、pad 等不是接地的導體畫在 `DRAW` 上，各以 `conductor_region` 宣告。
- 開口裡必須接地的金屬要併入接地：子 cell 用 `ground_plane_contributions`，cell 自己用 `include_layer`。
- 要畫遮罩，不能只畫蝕刻。以蝕刻宣告的接地只從 die 挖掉間隙，因此也蓋住訊號線，Simulation DRC 會拒絕這個重疊。製程用的蝕刻是 `GROUND_MASK − DRAW`，由 R13 推導。

唯一的例外是元件本身的接地有特殊設計的 cell。它要列在測試的例外清單上並附上理由；目前清單是空的。曾有五個模擬 cell 把接地畫在 `DRAW` 上，其中 `grounded_square_pad_qubit_coupon` 與 `grounded_circular_pad_qubit_coupon` 畫的接地沒有任何紀錄讀取（[#136](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/issues/136)）。

![**問題。** 每個圖層一個面板：`DRAW` 上的 pad 與手畫的接地、`GROUND_MASK` 上的開口，以及 `SUBSTRATE_AREA` 上的 die。最後一個面板以紅色標出畫在遮罩外的金屬，那裡配方本來就會產生接地。](../_static/images/contributing/zh-TW/r19-problem.svg)

![**結果。** 同樣的面板，`DRAW` 上只有 pad：配方由 die 與開口產生接地，遮罩外沒有繪製的金屬。](../_static/images/contributing/zh-TW/r19-result.svg)

```python
from orcapen_sc_pdk.helpers.layout import conductor_region

DIE = LAYER.D0_SUBSTRATE_AREA
# Named apart from R13's PAD and CLEARANCE: the page's examples share one namespace.
PAD_BOX, OPENING_BOX, DIE_BOX = (-50, -50, 50, 50), (-70, -70, 70, 70), (-200, -200, 200, 200)


def pad_cell(ground_records):
    """A pad in its opening on a die, with the PAD record and the ground records given."""
    c = gf.Component()
    c.add_polygon(box(*PAD_BOX), layer=DRAW)
    c.add_polygon(box(*OPENING_BOX), layer=MASK)
    c.add_polygon(box(*DIE_BOX), layer=DIE)
    c.info["component_semantics"] = {
        "schema_version": 2,
        "conductor_regions": [
            conductor_region("PAD", "D0_TOP_M1", DRAW, (0.0, 0.0)),
            *ground_records,
        ],
    }
    return c


def pad_with_drawn_ground():  # don't: the ground is drawn on DRAW as well
    c = pad_cell([conductor_region("GROUND", "D0_TOP_M1", DRAW, (150.0, 0.0))])
    c.add_polygon(c.get_region(DIE) - c.get_region(MASK), layer=DRAW)
    return c


def pad_with_recipe_ground():  # do: one record that names the mask, and no drawn ground
    ground = {"semantic_id": "GROUND", "level": "D0_TOP_M1", "gds_layer": tuple(MASK)}
    return pad_cell([ground])


def drawn_ground(component):
    """Metal drawn outside the ground mask, where the recipe makes the ground, in DBU."""
    return component.get_region(DRAW, merge=True) - component.get_region(MASK, merge=True)


assert round(drawn_ground(pad_with_drawn_ground()).area() * gf.kcl.dbu**2) == 140400
assert drawn_ground(pad_with_recipe_ground()).is_empty()
```

**如何檢查。** `tests/test_simulation_ground_recipe.py` 會找出 `orcapen_sc_pdk/cells/simulation/` 下每個宣告 `component_semantics` 的 cell，並在 CI 的 package job 中檢查：它畫在各表面 `M1_DRAW` 上的每個多邊形都有紀錄讀取；在 PDK 以配方建構 M1 的每個表面上，die 包住所有圖形、遮罩蓋住每個繪製的導體，而且恰好一筆紀錄宣告接地。遮罩蓋住整個 die 時沒有接地，此時也不能有紀錄宣告接地。
