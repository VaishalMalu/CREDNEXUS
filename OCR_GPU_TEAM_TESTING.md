# CredNexus – GPU Team Testing & Validation Guide

## 1. Prerequisites
- **Python**: 3.12 (`.venv`)
- **Installed OCR/Document Packages**:
  - `docling==2.159.1`
  - `rapidocr==3.10.1`
  - `surya-ocr==0.24.1`
  - `pymupdf` (`fitz`)
  - `paddleocr` (`PaddleOCR-VL-v1.6`)
- **GPU**: NVIDIA GPU (e.g. T4 / L4 / A10G) with CUDA-enabled `paddlepaddle-gpu`.

## 2. Environment Setup
```powershell
$env:PADDLEOCR_VL_DEVICE = "gpu:0"
$env:INGESTION_USE_FAST_CPU_OCR = "false"
$env:INGESTION_PADDLE_DPI = "175"
$env:INGESTION_PADDLE_TIMEOUT_S = "12.0"
$env:INGESTION_MAX_WORKERS = "4"
$env:INGESTION_REDACTION_SALT = "your-secret-salt"
$env:INGESTION_CACHE_DIR = "./data/ingestion_cache"
```

## 3. Verify GPU & PaddleOCR-VL v1.6 Initialization
```powershell
nvidia-smi
$env:PYTHONPATH = "d:\Projects\virtusaupdate dec\CREDNEXUS\server\src"
& "d:\Projects\virtusaupdate dec\CREDNEXUS\.venv\Scripts\python.exe" -c "
from crednexus.modules.document_intelligence.application.services.paddle_ocr_adapter import get_paddle_ocr_adapter
adapter = get_paddle_ocr_adapter()
print('PaddleOCR-VL initialized:', adapter is not None)
"
```

## 4. Run Real-Document & Benchmark Validation
```powershell
# 1. Unit & Audit Suite
& "d:\Projects\virtusaupdate dec\CREDNEXUS\.venv\Scripts\pytest.exe" "d:\Projects\virtusaupdate dec\CREDNEXUS\server\tests\unit\test_document_intelligence_audit.py" "d:\Projects\virtusaupdate dec\CREDNEXUS\server\tests\unit\test_ingestion_pipeline.py" "d:\Projects\virtusaupdate dec\CREDNEXUS\server\tests\unit\test_paddleocr_document_engine.py" -q

# 2. Benchmark
$env:PYTHONPATH = "d:\Projects\virtusaupdate dec\CREDNEXUS\server\src"
& "d:\Projects\virtusaupdate dec\CREDNEXUS\.venv\Scripts\python.exe" "d:\Projects\virtusaupdate dec\CREDNEXUS\server\scripts\benchmark_ingestion.py"
```

## 5. Teammate Test Report Template
- **GPU Model / CUDA Version**:
- **Cold-start init time (s)**:
- **PAN / Aadhaar / Udyam avg latency (s/page)**:
- **GSTR / Balance Sheet / ITR avg latency (s/page)**:
- **Escalation rate**:
- **Failures / Tracebacks (if any)**:
