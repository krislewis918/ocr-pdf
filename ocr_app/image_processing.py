"""Tiền xử lý ảnh OCR mà không thay đổi hình ảnh gốc trong PDF kết quả."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageEnhance, ImageOps, ImageStat

from .models import PageAdjustment


def create_orientation_probe(source: Path, target: Path) -> Path:
    """Tạo ảnh nhỏ, tương phản rõ để Tesseract OSD xác định chiều trang nhanh hơn."""
    with Image.open(source) as opened:
        dpi = opened.info.get("dpi", (300, 300))
        image = ImageOps.grayscale(opened)
        image.thumbnail((3200, 3200), Image.Resampling.LANCZOS)
        image = ImageOps.autocontrast(image, cutoff=(0.5, 0.5))
        image.save(target, format="PNG", optimize=True, dpi=dpi)
    return target


def _otsu_threshold(image: Image.Image) -> int:
    histogram = image.histogram()
    total = sum(histogram)
    if total <= 0:
        return 180
    sum_total = sum(index * count for index, count in enumerate(histogram))
    background_weight = 0
    background_sum = 0
    best_variance = -1.0
    best_threshold = 180
    for threshold, count in enumerate(histogram):
        background_weight += count
        if background_weight == 0:
            continue
        foreground_weight = total - background_weight
        if foreground_weight == 0:
            break
        background_sum += threshold * count
        background_mean = background_sum / background_weight
        foreground_mean = (sum_total - background_sum) / foreground_weight
        variance = (
            background_weight
            * foreground_weight
            * (background_mean - foreground_mean) ** 2
        )
        if variance > best_variance:
            best_variance = variance
            best_threshold = threshold
    return best_threshold


def _projection_score(image: Image.Image, angle: float) -> int:
    rotated = image.rotate(
        angle,
        resample=Image.Resampling.NEAREST,
        expand=False,
        fillcolor=255,
    )
    raw = rotated.tobytes()
    width, height = rotated.size
    return sum(raw[row * width : (row + 1) * width].count(0) ** 2 for row in range(height))


def estimate_deskew_angle(source: Image.Image) -> float:
    """Ước lượng góc hiệu chỉnh trong khoảng ±5° bằng độ thẳng của các dòng chữ."""
    probe = ImageOps.grayscale(source)
    probe.thumbnail((900, 1200), Image.Resampling.LANCZOS)
    probe = ImageOps.autocontrast(probe, cutoff=(0.5, 0.5))
    threshold = _otsu_threshold(probe)
    binary = probe.point(lambda value: 0 if value < threshold else 255, mode="1").convert("L")
    dark_ratio = binary.histogram()[0] / max(binary.width * binary.height, 1)
    if dark_ratio < 0.002 or dark_ratio > 0.45:
        return 0.0

    base_score = _projection_score(binary, 0.0)
    coarse_angles = [value / 2 for value in range(-10, 11)]
    best_angle = max(coarse_angles, key=lambda angle: _projection_score(binary, angle))
    fine_angles = [best_angle + value / 10 for value in range(-5, 6)]
    fine_scores = {
        round(angle, 3): _projection_score(binary, angle) for angle in fine_angles
    }
    best_angle = max(fine_scores, key=fine_scores.get)  # type: ignore[arg-type]
    best_score = fine_scores[best_angle]
    if abs(best_angle) < 0.15 or best_score < base_score * 1.01:
        return 0.0
    return round(max(-5.0, min(5.0, best_angle)), 2)


def enhance_if_faint(image: Image.Image) -> tuple[Image.Image, bool]:
    """Tăng tương phản nhẹ cho scan mờ; không threshold cứng để giữ dấu tiếng Việt."""
    grayscale = ImageOps.grayscale(image)
    stats = ImageStat.Stat(grayscale)
    histogram = grayscale.histogram()
    total = max(sum(histogram), 1)

    def percentile(fraction: float) -> int:
        target = total * fraction
        running = 0
        for value, count in enumerate(histogram):
            running += count
            if running >= target:
                return value
        return 255

    contrast_span = percentile(0.98) - percentile(0.02)
    darkest, lightest = grayscale.getextrema()
    if darkest >= 245:
        return grayscale, False
    # Trang ít chữ có độ lệch chuẩn thấp dù chữ đã đen rõ. Không enhancement
    # loại trang này vì clipping anti-alias có thể làm giảm khả năng nhận diện.
    if darkest <= 80 and lightest >= 230:
        return grayscale, False
    faint = stats.stddev[0] < 42 or contrast_span < 145
    if not faint:
        return grayscale, False
    enhanced = ImageOps.autocontrast(grayscale, cutoff=(0.5, 0.5))
    enhanced = ImageEnhance.Contrast(enhanced).enhance(1.12)
    return enhanced, True


def prepare_ocr_image(
    source: Path,
    target: Path,
    *,
    rotation_clockwise: int,
    auto_deskew: bool,
    enhance_faint_scan: bool,
) -> PageAdjustment:
    """Xoay/deskew/enhance ảnh làm việc rồi lưu PNG cho Tesseract."""
    with Image.open(source) as opened:
        image = ImageOps.grayscale(opened)
        rotation_clockwise %= 360
        if rotation_clockwise:
            image = image.rotate(
                -rotation_clockwise,
                resample=Image.Resampling.BICUBIC,
                expand=True,
                fillcolor=255,
            )
        deskew_degrees = estimate_deskew_angle(image) if auto_deskew else 0.0
        if deskew_degrees:
            image = image.rotate(
                deskew_degrees,
                resample=Image.Resampling.BICUBIC,
                expand=False,
                fillcolor=255,
            )
        if enhance_faint_scan:
            image, enhanced = enhance_if_faint(image)
        else:
            enhanced = False
        image.save(target, format="PNG", optimize=True, dpi=(300, 300))
    return PageAdjustment(rotation_clockwise, deskew_degrees, enhanced)
