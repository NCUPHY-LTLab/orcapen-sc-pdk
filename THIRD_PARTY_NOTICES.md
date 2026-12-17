# Third-party notices

OrcaPen's project license does not transfer third-party ownership or replace
licenses and attribution attached to incorporated or referenced material.
Installed dependencies are distributed separately under their own terms.

## Quantum RF PDK

[Quantum RF PDK](https://github.com/gdsfactory/quantum-rf-pdk) is an external
reference. Any portions derived from it retain its original MIT notice:

Copyright (c) 2024 gdsfactory

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## Kosen reference geometry

The existing attribution in `orcapen_sc_pdk/cells/layout/qubit.py` and its
component source metadata identifies S. Kosen et al., *Signal Crosstalk in a
Flip-Chip Quantum Processor*, PRX Quantum 5, 030350 (2024),
<https://doi.org/10.1103/PRXQuantum.5.030350>, under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

The public preview is an independent parametric adaptation, not an
author-supplied fabrication mask or an endorsed implementation. Its source
attribution and description of changes remain intact. The project MIT notice
does not relicense third-party material identified by those notices.

## Documentation theme

The vendored Askr extension and its assets retain their own license and
third-party notices under `docs/_extensions/arfiligol/askr/`. Their inclusion
in the documentation source does not replace those terms with the project MIT
notice.

## Plotly.js

The documentation's interactive charts load `docs/simulation/charts/plotly.min.js`,
plotly.js 3.6.0 as the Plotly Python package 6.8.0 ships it, copied unchanged by
`notebooks/ComponentSimulation/EsEigenmodeStudy/scripts/plot_comparison.py`. The
file keeps its own header, "Copyright 2012-2026, Plotly, Inc. Licensed under the
MIT license"; the Plotly package that supplies it carries this notice:

MIT License

Copyright (c) 2016-2024 Plotly Technologies Inc.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
