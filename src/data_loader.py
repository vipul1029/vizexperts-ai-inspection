"""Input loading and validation for images, segmentation masks and JSON mappings.

Every loader accepts either a filesystem path or raw bytes (the latter is what
the Streamlit uploader provides), validates the content and raises
``InputValidationError`` with a human-readable message on failure.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import cv2
import numpy as np

Source = Union[str, Path, bytes, bytearray]


class InputValidationError(ValueError):
    """Raised when an input file is missing, unreadable or semantically invalid."""


@dataclass
class ComponentSpec:
    """One entry of the JSON component mapping."""
    name: str
    stencil_value: int
    node_id: Optional[int] = None
    json_index: int = 0


@dataclass
class MaskDecoding:
    """Describes how the label map was extracted from the raw mask file."""
    raw_shape: Tuple[int, ...]
    raw_dtype: str
    encoding: str
    channel_used: Optional[str]
    notes: List[str] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# Raw readers
# --------------------------------------------------------------------------- #
def _read_bytes(source: Source) -> Tuple[bytes, str]:
    if isinstance(source, (bytes, bytearray)):
        if len(source) == 0:
            raise InputValidationError("Uploaded file is empty")
        return bytes(source), "<uploaded bytes>"
    path = Path(source)
    if not path.is_file():
        raise InputValidationError(f"File not found: {path}")
    data = path.read_bytes()
    if len(data) == 0:
        raise InputValidationError(f"File is empty: {path}")
    return data, str(path)


def _decode_unchanged(source: Source) -> Tuple[np.ndarray, str]:
    data, label = _read_bytes(source)
    arr = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    if arr is None:
        raise InputValidationError(f"Could not decode image data: {label}")
    return arr, label


def load_image(source: Source, min_side: int = 64) -> np.ndarray:
    """Load an image as 8-bit 3-channel BGR.

    Handles grayscale, BGRA (alpha is composited onto black, matching the CAD
    renders) and 16-bit inputs.
    """
    img, label = _decode_unchanged(source)
    if img.dtype == np.uint16:
        img = (img / 257.0).round().astype(np.uint8)
    elif img.dtype != np.uint8:
        raise InputValidationError(f"Unsupported image dtype {img.dtype} in {label}")
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    elif img.ndim == 3 and img.shape[2] == 4:
        alpha = img[..., 3:4].astype(np.float32) / 255.0
        img = (img[..., :3].astype(np.float32) * alpha).round().astype(np.uint8)
    elif img.ndim != 3 or img.shape[2] != 3:
        raise InputValidationError(f"Unsupported channel layout {img.shape} in {label}")
    if min(img.shape[:2]) < min_side:
        raise InputValidationError(f"Image too small ({img.shape[1]}x{img.shape[0]}): {label}")
    return np.ascontiguousarray(img)


def load_mask(source: Source) -> Tuple[np.ndarray, MaskDecoding]:
    """Load a segmentation mask and return an integer label map.

    The channel encoding is detected from the data rather than assumed:
      * single-channel masks are used directly;
      * if exactly one colour channel varies, that channel holds the labels;
      * if all colour channels are identical the mask is treated as grayscale;
      * otherwise the channels are packed as R + 256*G + 65536*B.
    """
    raw, label = _decode_unchanged(source)
    notes: List[str] = []
    if raw.dtype not in (np.uint8, np.uint16):
        raise InputValidationError(f"Unsupported mask dtype {raw.dtype} in {label}")

    if raw.ndim == 2:
        return raw.astype(np.int32), MaskDecoding(raw.shape, str(raw.dtype), "single_channel", "gray", notes)

    channels = [raw[..., i] for i in range(raw.shape[2])]
    names = ["B", "G", "R", "A"][: raw.shape[2]]
    if raw.shape[2] == 4:
        alpha = channels[3]
        if alpha.min() == alpha.max():
            notes.append(f"Alpha channel is constant ({int(alpha.min())}); ignored")
        else:
            notes.append("Alpha channel varies; ignored for labels")
        channels, names = channels[:3], names[:3]

    varying = [i for i, ch in enumerate(channels) if ch.min() != ch.max()]
    if not varying:
        labels = channels[0].astype(np.int32)
        enc, used = "constant", names[0]
        notes.append("Mask is constant: no components can be extracted")
    elif len(varying) == 1:
        i = varying[0]
        labels = channels[i].astype(np.int32)
        enc, used = "single_varying_channel", names[i]
        others = [names[j] for j in range(len(channels)) if j != i]
        notes.append(f"Labels stored in {names[i]} channel; {', '.join(others)} constant")
    elif all(np.array_equal(channels[0], c) for c in channels[1:]):
        labels = channels[0].astype(np.int32)
        enc, used = "grayscale_replicated", "B=G=R"
    else:
        # Radix-256 packing is only unambiguous for 8-bit channels. A 16-bit
        # multi-channel mask would alias values, so it is rejected rather than
        # decoded into meaningless labels.
        if raw.dtype != np.uint8:
            raise InputValidationError(
                f"Mask {label}: multiple {raw.dtype} channels vary; radix-256 RGB packing "
                "is only defined for 8-bit channels. Provide a single-channel label mask.")
        b, g, r = (c.astype(np.int64) for c in channels[:3])
        labels = (r + 256 * g + 65536 * b).astype(np.int64)
        enc, used = "packed_rgb", "R+256G+65536B"
        notes.append("Multiple channels vary; labels packed as R + 256*G + 65536*B")
    return labels, MaskDecoding(raw.shape, str(raw.dtype), enc, used, notes)


def load_component_map(source: Union[Source, Dict[str, Any]],
                       mask_filename: Optional[str] = None) -> Tuple[List[ComponentSpec], List[str]]:
    """Load the JSON part-name -> stencil-value mapping.

    Returns the component list (in JSON order) and a list of warnings. The JSON
    is expected to be ``{ "<mask file name>": [ {"Name":..., "StencilValue":...}, ...] }``.
    If the key does not match ``mask_filename`` but only one key exists, it is
    used and the mismatch is reported.
    """
    warnings: List[str] = []
    if isinstance(source, dict):
        data = source
    else:
        raw, label = _read_bytes(source)
        try:
            data = json.loads(raw.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise InputValidationError(f"Invalid JSON mapping ({label}): {exc}") from exc

    if isinstance(data, list):
        entries = data
        warnings.append("JSON root is a list; using it directly as the component list")
    elif isinstance(data, dict):
        if not data:
            raise InputValidationError("JSON mapping is empty")
        list_keys = [k for k, v in data.items() if isinstance(v, list)]
        if not list_keys:
            raise InputValidationError("JSON mapping has no list of components")
        if mask_filename and mask_filename in data:
            key = mask_filename
        else:
            key = list_keys[0]
            if mask_filename and key != mask_filename:
                warnings.append(f"JSON key '{key}' does not match mask file name '{mask_filename}'; using '{key}'")
            if len(list_keys) > 1:
                warnings.append(f"JSON has {len(list_keys)} mask keys; using '{key}'")
        entries = data[key]
    else:
        raise InputValidationError("JSON root must be an object or a list")

    specs: List[ComponentSpec] = []
    seen_values: Dict[int, str] = {}
    seen_names: Dict[str, int] = {}
    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise InputValidationError(f"Entry {idx} is not an object")
        name = entry.get("Name")
        value = entry.get("StencilValue")
        if name is None or value is None:
            raise InputValidationError(f"Entry {idx} is missing 'Name' or 'StencilValue'")
        try:
            value = int(value)
        except (TypeError, ValueError) as exc:
            raise InputValidationError(f"Entry {idx} has non-integer StencilValue {value!r}") from exc
        if value < 0:
            raise InputValidationError(f"Entry {idx} has negative StencilValue {value}")
        if value in seen_values:
            warnings.append(f"Stencil value {value} used by both '{seen_values[value]}' and '{name}'")
        if name in seen_names:
            warnings.append(f"Duplicate component name '{name}' (stencil {seen_names[name]} and {value})")
        seen_values[value] = name
        seen_names[name] = value
        specs.append(ComponentSpec(name=str(name), stencil_value=value,
                                   node_id=entry.get("NodeId"), json_index=idx))
    if not specs:
        raise InputValidationError("JSON mapping contains no components")
    return specs, warnings


def image_format(source: Source) -> str:
    """Best-effort file format detection from magic bytes."""
    data, _ = _read_bytes(source)
    head = data[:16]
    if head.startswith(b"\x89PNG"):
        return "PNG"
    if head.startswith(b"BM"):
        return "BMP"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "WEBP"
    if head.startswith(b"\xff\xd8"):
        return "JPEG"
    if head[:4] in (b"II*\x00", b"MM\x00*"):
        return "TIFF"
    return "UNKNOWN"
