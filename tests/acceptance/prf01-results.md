# PRF-01 viewer edit measurements

Measured on 2026-12-02 with GTK 3 on private X11 (Xvfb) sessions. The same
[measurement runner](viewer_edit_measure.py) opened the 20,000- and
200,000-line samples on each revision. The timings cover synchronous
`Gtk.TextBuffer.insert` and its callbacks. Each row measures a snapshot
boundary in an edited buffer and the median of ten coalesced edits.

## Baseline `21bfd635c9df1fe90809b1b005c5da684854e8c1`

| Lines | Gutter | Post-pause edit ms | Median coalesced edit ms | Post-pause reads | Coalesced reads | Coalesced gutter change events |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: |
| 20000 | hidden | 19.541 | 26.709 | 2 | 10 | 20 |
| 20000 | visible | 34.583 | 48.112 | 2 | 10 | 20 |
| 200000 | hidden | 546.899 | 543.767 | 2 | 10 | 20 |
| 200000 | visible | 448.904 | 544.045 | 2 | 10 | 20 |

## Candidate `7856d523f4223b68fe28c123322ff91d7b23d3cf`

| Lines | Gutter | Post-pause edit ms | Median coalesced edit ms | Post-pause reads | Coalesced reads | Coalesced gutter change events |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: |
| 20000 | hidden | 1.814 | 0.023 | 1 | 0 | 0 |
| 20000 | visible | 1.121 | 0.014 | 1 | 0 | 0 |
| 200000 | hidden | 9.503 | 0.019 | 1 | 0 | 0 |
| 200000 | visible | 10.026 | 0.013 | 1 | 0 | 0 |

Coalesced editing performed zero whole-buffer reads and zero line-number
buffer changes. An edit after a pause copied the dirty snapshot once. At
200,000 lines that edit took 9.5–10.0 ms. Keep the bounded snapshot model
for this workload. The structural tests cover the read counts, hidden gutter,
and clean state when undo or redo reaches the saved boundary.
