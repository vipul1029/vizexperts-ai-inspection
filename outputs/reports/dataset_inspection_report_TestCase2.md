# Dataset inspection report: dataset (TestCase2)

## Files

| Role | Filename | Format | Width | Height | Bytes |
|---|---|---|---|---|---|
| cad | FG_00.png | PNG | 2902 | 2176 | 2854266 |
| mask | Mask_00_00.bmp | BMP | 2902 | 2176 | 25259062 |
| json | 0000.json | JSON |  |  | 2505 |
| real:BG_00 | BG_00.png | PNG | 2902 | 2176 | 5790228 |

## Mask

- Raw array: shape [2176, 2902, 3], dtype uint8; encoding `single_varying_channel` (labels in channel R)
- Labels stored in R channel; B, G constant
- Unique mask values: 23 incl. background (22 component values)
- JSON entries: 32; components with a valid visible region: 8
- Minimum region area for validity: 150 px

## Components

| Stencil | Name | Raw px | Fragments | Visible area | BBox (x,y,w,h) | Valid | Remarks |
|---|---|---|---|---|---|---|---|
| 1 | Side cover 2 | 0 | 0 | 0 |  | no | Stencil value not present in mask |
| 2 | Side cover-1 | 543870 | 1 | 543870 | 1038,622,877,698 | yes | Valid visible region |
| 3 | Large_washer-2 | 0 | 0 | 0 |  | no | Stencil value not present in mask |
| 4 | Large_washer-3 | 40 | 19 | 0 | 547,1337,39,132 | no | Only scattered fragments (19 pieces, largest 10px < 150px): hidden/occluded in CAD view |
| 5 | Large_washer-4 | 37 | 24 | 0 | 504,435,38,125 | no | Only scattered fragments (24 pieces, largest 5px < 150px): hidden/occluded in CAD view |
| 6 | Large_washer-5 | 0 | 0 | 0 |  | no | Stencil value not present in mask |
| 7 | Large_washer-1 | 58 | 29 | 0 | 547,1332,27,136 | no | Only scattered fragments (29 pieces, largest 11px < 150px): hidden/occluded in CAD view |
| 8 | Small_Washer_2 | 1513 | 263 | 0 | 534,288,1839,1324 | no | Only scattered fragments (263 pieces, largest 30px < 150px): hidden/occluded in CAD view |
| 9 | Small_Washer_1 | 1000 | 265 | 0 | 504,413,1411,907 | no | Only scattered fragments (265 pieces, largest 32px < 150px): hidden/occluded in CAD view |
| 10 | Nuts_M10_5 | 0 | 0 | 0 |  | no | Stencil value not present in mask |
| 11 | Nuts_M10_4 | 24 | 16 | 0 | 547,1359,28,109 | no | Only scattered fragments (16 pieces, largest 3px < 150px): hidden/occluded in CAD view |
| 12 | Nuts_M10_3 | 0 | 0 | 0 |  | no | Stencil value not present in mask |
| 13 | Nuts_M10_2 | 0 | 0 | 0 |  | no | Stencil value not present in mask |
| 14 | Nuts_M10_1 | 60 | 26 | 0 | 504,413,41,147 | no | Only scattered fragments (26 pieces, largest 17px < 150px): hidden/occluded in CAD view |
| 15 | Bolts_M10_5 | 4292 | 138 | 4079 | 548,1332,37,136 | yes | Valid visible region (213 sliver px discarded) |
| 16 | Bolts_M10_4 | 1746 | 366 | 0 | 534,288,1838,1324 | no | Only scattered fragments (366 pieces, largest 16px < 150px): hidden/occluded in CAD view |
| 17 | Bolts_M10_3 | 787 | 98 | 0 | 539,413,1377,908 | no | Only scattered fragments (98 pieces, largest 25px < 150px): hidden/occluded in CAD view |
| 18 | Bolts_M10_2 | 0 | 0 | 0 |  | no | Stencil value not present in mask |
| 19 | Bolts_M10_1 | 4752 | 7 | 4715 | 505,413,41,147 | yes | Valid visible region (37 sliver px discarded) |
| 20 | Nuts_M8_6 | 0 | 0 | 0 |  | no | Stencil value not present in mask |
| 21 | Nuts_M8_5 | 66 | 50 | 0 | 1080,1167,116,134 | no | Only scattered fragments (50 pieces, largest 10px < 150px): hidden/occluded in CAD view |
| 22 | Nuts_M8_4 | 122 | 58 | 0 | 539,414,1333,881 | no | Only scattered fragments (58 pieces, largest 9px < 150px): hidden/occluded in CAD view |
| 23 | Nuts_M8_3 | 129 | 56 | 0 | 580,650,613,812 | no | Only scattered fragments (56 pieces, largest 40px < 150px): hidden/occluded in CAD view |
| 24 | Nuts_M8_2 | 2267 | 366 | 0 | 535,288,1837,1324 | no | Only scattered fragments (366 pieces, largest 26px < 150px): hidden/occluded in CAD view |
| 25 | Nuts_M8_1 | 30 | 6 | 0 | 540,429,6,119 | no | Only scattered fragments (6 pieces, largest 5px < 150px): hidden/occluded in CAD view |
| 26 | Bolts_M8_6 | 0 | 0 | 0 |  | no | Stencil value not present in mask |
| 27 | Bolts_M8_5 | 0 | 0 | 0 |  | no | Stencil value not present in mask |
| 28 | Bolts_M8_4 | 11937 | 7 | 11900 | 1080,1167,116,135 | yes | Valid visible region (37 sliver px discarded) |
| 29 | Bolts_M8_3 | 11617 | 7 | 11580 | 1753,1164,119,131 | yes | Valid visible region (37 sliver px discarded) |
| 30 | Bolts_M8_2 | 12172 | 1 | 12172 | 1073,651,120,136 | yes | Valid visible region |
| 31 | Bolts_M8_1 | 12333 | 1 | 12333 | 1766,658,123,134 | yes | Valid visible region |
| 32 | Box | 1683406 | 1 | 1683406 | 535,288,1837,1324 | yes | Valid visible region |

_BBox: visible region for valid components; bounding box of all stray pixels otherwise._

## Dataset inconsistencies

- JSON key '0000_00.bmp' does not match mask file name 'Mask_00_00.bmp'; using '0000_00.bmp'
- JSON stencil values with no mask pixels: [1, 3, 6, 10, 12, 13, 18, 20, 26, 27]
- Stencil values present only as anti-aliasing slivers (part hidden in CAD view): [4, 5, 7, 8, 9, 11, 14, 16, 17, 21, 22, 23, 24, 25]
- Assignment text lists .webp files; the supplied images are PNG (handled transparently).
