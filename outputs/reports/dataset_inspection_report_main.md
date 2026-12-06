# Dataset inspection report: dataset (main)

## Files

| Role | Filename | Format | Width | Height | Bytes |
|---|---|---|---|---|---|
| cad | FG_00.png | PNG | 4032 | 3024 | 4756494 |
| mask | Mask_00_00.bmp | BMP | 4032 | 3024 | 48771126 |
| json | 0000.json | JSON |  |  | 2832 |
| real:BG_00 | BG_00.png | PNG | 4032 | 3024 | 6317610 |
| real:BG_00_TestImage | BG_00_TestImage.png | PNG | 4032 | 3024 | 5424269 |
| real:BG_00_TestImage2 | BG_00_TestImage2.png | PNG | 4032 | 3024 | 5512418 |
| real:BG_00_TestImage3 | BG_00_TestImage3.png | PNG | 4032 | 3024 | 7236647 |

## Mask

- Raw array: shape [3024, 4032, 3], dtype uint8; encoding `single_varying_channel` (labels in channel R)
- Labels stored in R channel; B, G constant
- Unique mask values: 30 incl. background (29 component values)
- JSON entries: 32; components with a valid visible region: 14
- Minimum region area for validity: 243 px

## Components

| Stencil | Name | Raw px | Fragments | Visible area | BBox (x,y,w,h) | Valid | Remarks |
|---|---|---|---|---|---|---|---|
| 1 | side_cover | 4333 | 925 | 0 | 1254,192,1821,1929 | no | Only scattered fragments (925 pieces, largest 181px < 243px): hidden/occluded in CAD view |
| 2 | box | 2672169 | 1 | 2672169 | 1254,193,1821,1928 | yes | Valid visible region |
| 3 | slanted_plate | 358 | 262 | 0 | 1404,918,1379,1139 | no | Only scattered fragments (262 pieces, largest 12px < 243px): hidden/occluded in CAD view |
| 4 | small_washer_2 | 700 | 404 | 0 | 1405,878,1531,1180 | no | Only scattered fragments (404 pieces, largest 23px < 243px): hidden/occluded in CAD view |
| 5 | small_washer_1 | 531 | 291 | 0 | 1517,633,1266,1424 | no | Only scattered fragments (291 pieces, largest 28px < 243px): hidden/occluded in CAD view |
| 6 | large_washer_5 | 14443 | 334 | 13905 | 1517,1897,234,159 | yes | Valid visible region (538 sliver px discarded) |
| 7 | large_washer_4 | 25535 | 166 | 25289 | 1405,919,284,257 | yes | Valid visible region (246 sliver px discarded) |
| 8 | large_washer_3 | 12775 | 153 | 12537 | 2553,1851,229,174 | yes | Valid visible region (238 sliver px discarded) |
| 9 | large_washer_2 | 17200 | 71 | 17071 | 2040,1433,251,209 | yes | Valid visible region (129 sliver px discarded) |
| 10 | large_washer_1 | 23418 | 1 | 23418 | 2658,879,277,255 | yes | Valid visible region |
| 11 | M10_nuts_5 | 291 | 199 | 0 | 1450,961,1387,1096 | no | Only scattered fragments (199 pieces, largest 17px < 243px): hidden/occluded in CAD view |
| 12 | M10_nuts_4 | 211 | 157 | 0 | 2079,633,674,1409 | no | Only scattered fragments (157 pieces, largest 10px < 243px): hidden/occluded in CAD view |
| 13 | M10_nuts_3 | 199 | 130 | 0 | 1243,890,1674,1098 | no | Only scattered fragments (130 pieces, largest 27px < 243px): hidden/occluded in CAD view |
| 14 | M10_nuts_2 | 72 | 52 | 0 | 1261,888,445,1204 | no | Only scattered fragments (52 pieces, largest 4px < 243px): hidden/occluded in CAD view |
| 15 | M10_nuts_1 | 105 | 66 | 0 | 2589,1883,173,143 | no | Only scattered fragments (66 pieces, largest 4px < 243px): hidden/occluded in CAD view |
| 16 | M8_nuts_3 | 6916 | 225 | 6480 | 2576,634,72,111 | yes | Valid visible region (436 sliver px discarded) |
| 17 | M8_nuts_6 | 267 | 156 | 0 | 2494,659,423,1383 | no | Only scattered fragments (156 pieces, largest 7px < 243px): hidden/occluded in CAD view |
| 18 | M8_nuts_5 | 114 | 93 | 0 | 2143,1104,725,914 | no | Only scattered fragments (93 pieces, largest 5px < 243px): hidden/occluded in CAD view |
| 19 | M8_nuts_4 | 84 | 69 | 0 | 2080,1470,180,158 | no | Only scattered fragments (69 pieces, largest 3px < 243px): hidden/occluded in CAD view |
| 20 | M8_nuts_1 | 394 | 256 | 0 | 1244,659,1672,1432 | no | Only scattered fragments (256 pieces, largest 24px < 243px): hidden/occluded in CAD view |
| 21 | M8_nuts_2 | 109 | 62 | 0 | 1261,889,451,1164 | no | Only scattered fragments (62 pieces, largest 3px < 243px): hidden/occluded in CAD view |
| 22 | hex nut style 1 gradeab_iso-7_BRep_1.019 | 20258 | 1 | 20258 | 2589,1883,173,159 | yes | Valid visible region |
| 23 | hex nut style 1 gradeab_iso-7_BRep_1.020 | 24811 | 1 | 24811 | 2080,1471,180,182 | yes | Valid visible region |
| 24 | hex nut style 1 gradeab_iso-7_BRep_1.021 | 30763 | 54 | 30683 | 2698,931,218,193 | yes | Valid visible region (80 sliver px discarded) |
| 25 | hex nut style 1 gradeab_iso-7_BRep_1.017 | 31493 | 1 | 31493 | 1450,962,191,213 | yes | Valid visible region |
| 26 | hex nut style 1 gradeab_iso-7_BRep_1.018 | 20102 | 1 | 20102 | 1555,1931,157,160 | yes | Valid visible region |
| 27 | hex nut style 1 gradeab_iso-7_BRep_1.003 | 3107 | 1 | 3107 | 1244,889,36,131 | yes | Valid visible region |
| 28 | hex nut style 1 gradeab_iso-7_BRep_1.004 | 18 | 10 | 0 | 2575,659,16,63 | no | Only scattered fragments (10 pieces, largest 4px < 243px): hidden/occluded in CAD view |
| 29 | hex nut style 1 gradeab_iso-7_BRep_1.001 | 0 | 0 | 0 |  | no | Stencil value not present in mask |
| 30 | hex nut style 1 gradeab_iso-7_BRep_1.002 | 0 | 0 | 0 |  | no | Stencil value not present in mask |
| 31 | hex nut style 1 gradeab_iso-7_BRep_1.027 | 0 | 0 | 0 |  | no | Stencil value not present in mask |
| 32 | hex nut style 1 gradeab_iso-7_BRep_1.028 | 5565 | 1 | 5565 | 2494,660,97,64 | yes | Valid visible region |

_BBox: visible region for valid components; bounding box of all stray pixels otherwise._

## Dataset inconsistencies

- JSON stencil values with no mask pixels: [29, 30, 31]
- Stencil values present only as anti-aliasing slivers (part hidden in CAD view): [1, 3, 4, 5, 11, 12, 13, 14, 15, 17, 18, 19, 20, 21, 28]
- Assignment text lists .webp files; the supplied images are PNG (handled transparently).
