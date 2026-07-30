# TÀI LIỆU THIẾT KẾ KỸ THUẬT

## VLearn Deep Dive – AI Tutor với Local PDF RAG và Web Search có kiểm soát

**Phiên bản:** 1.1
**Trạng thái:** Draft for Technical Review
**Kiến trúc:** Local-first PDF RAG
**Đối tượng:** AI Engineer, Backend Engineer, Data Engineer, Frontend Engineer, QA, DevOps, Security

---

# 1. Tổng quan hệ thống

## 1.1. Bối cảnh

VLearn hiện có AI Tutor hỗ trợ học viên giải thích nội dung trong slide hoặc tài liệu đang học.

Trong phạm vi dự án này, **kho học liệu local của VLearn được xác định là các file PDF thuộc khóa học**, bao gồm:

* Slide bài giảng được xuất thành PDF.
* Giáo trình.
* Tài liệu đọc thêm.
* Bài tập.
* Tài liệu hướng dẫn.
* Tài liệu tham khảo do giảng viên cung cấp.
* PDF scan hoặc tài liệu dạng ảnh.

AI Tutor phải ưu tiên sử dụng nội dung từ các PDF này trước khi sử dụng bất kỳ nguồn bên ngoài nào.

## 1.2. Nguyên tắc kỹ thuật

1. PDF là nguồn tri thức chính thức của khóa học.
2. Chatbot không truy vấn trực tiếp file PDF thô tại thời điểm trả lời.
3. PDF phải được trích xuất, làm sạch, chia đoạn, tạo embedding và lập chỉ mục trước.
4. Mọi câu hỏi đều chạy Local PDF Retrieval trước.
5. Web Search mặc định ở trạng thái tắt.
6. Web Search chỉ được thực hiện khi:

   * Nội dung không có hoặc không đủ trong PDF.
   * Câu hỏi yêu cầu thông tin mới.
   * Người dùng yêu cầu nghiên cứu hoặc tài liệu chính thức bên ngoài.
   * Người dùng đã đồng ý cho phép Web Search.
7. Không được xem lỗi trích xuất hoặc lỗi retrieval là `OUT_OF_SCOPE`.
8. Nội dung từ PDF và nội dung từ web phải được trình bày riêng biệt.
9. Mọi câu trả lời phải có khả năng truy ngược về file PDF và số trang tương ứng.

---

# 2. Phạm vi hệ thống

## 2.1. Trong phạm vi

* Upload và quản lý PDF khóa học.
* Phân loại PDF có text hoặc PDF scan.
* Trích xuất text, bảng, heading và cấu trúc trang.
* OCR cho PDF scan.
* Chuẩn hóa dữ liệu PDF.
* Chunking theo cấu trúc tài liệu.
* Tạo embedding.
* Lưu vào Vector Database.
* Hybrid retrieval trên nội dung PDF.
* Truy xuất theo khóa học, bài học, PDF và số trang.
* Phân loại câu hỏi trong hoặc ngoài phạm vi PDF.
* Xin consent trước khi Web Search.
* Web Search có kiểm soát.
* Sinh câu trả lời phân tách local và web.
* Citation tới file PDF, trang và nguồn web.
* Logging, monitoring và evaluation.

## 2.2. Ngoài phạm vi MVP

* Tự động thay đổi nội dung PDF gốc.
* Tự động cập nhật nội dung khóa học từ web.
* Tự động tạo giáo trình mới.
* Tự động lưu thông tin web vào kho chính thức.
* Đọc nội dung bên trong PDF được bảo vệ bằng mật khẩu khi không có quyền.
* Tự động trả lời từ Internet mà không có consent.
* Agent tự động thực hiện hành động trên hệ thống bên thứ ba.

---

# 3. Kiến trúc tổng thể

```text
┌────────────────────────────────────────────────┐
│                 VLearn Frontend                │
│ Chat UI – PDF Viewer – Text Selection – Source │
└───────────────────────┬────────────────────────┘
                        │
                        ▼
┌────────────────────────────────────────────────┐
│                  API Gateway                   │
│ Auth – Permission – Rate Limit – Request ID    │
└───────────────────────┬────────────────────────┘
                        │
                        ▼
┌────────────────────────────────────────────────┐
│              Deep Dive Orchestrator            │
│ Context – Workflow – Consent – Session State   │
└──────────────┬─────────────────────┬───────────┘
               │                     │
               ▼                     ▼
┌────────────────────────┐  ┌────────────────────┐
│ PDF Context Builder    │  │ Query Router       │
│ Course/Lesson/Page     │  │ Intent/Freshness   │
│ Selected Text          │  │ Scope Prediction   │
└──────────────┬─────────┘  └──────────┬─────────┘
               │                       │
               └────────────┬──────────┘
                            ▼
┌────────────────────────────────────────────────┐
│              Local PDF RAG Pipeline            │
│ Filter → Hybrid Search → Rerank → Evidence     │
└───────────────────────┬────────────────────────┘
                        ▼
┌────────────────────────────────────────────────┐
│             Retrieval Quality Gate             │
│ Relevance – Coverage – Extraction – OOS        │
└───────────────┬────────────────────────────────┘
                │
        ┌───────┴────────┐
        │                │
        ▼                ▼
LOCAL_ANSWERABLE    LOCAL_INSUFFICIENT
        │                │
        ▼                ▼
Local Answer       Consent Required
Generator               │
                        ├── Denied
                        │      └── Local Limited Answer
                        │
                        └── Granted
                               │
                               ▼
                    Controlled Web Retrieval
                               │
                               ▼
                    Evidence Reconciliation
                               │
                               ▼
                    Grounded Answer Generator
                               │
                               ▼
                    Citation and Safety Validator
                               │
                               ▼
                         Final Response
```

---

# 4. Kiến trúc xử lý PDF

## 4.1. Luồng ingestion tổng thể

```text
PDF Upload
    │
    ▼
File Validation
    │
    ▼
PDF Type Detection
    │
    ├── PDF có text layer
    │       │
    │       ▼
    │  PyMuPDF4LLM
    │
    └── PDF scan hoặc layout phức tạp
            │
            ▼
       LandingAI ADE
            │
            └── Không sử dụng được dịch vụ ngoài
                    │
                    ▼
             EasyOCR + OpenCV
    │
    ▼
Content Normalization
    │
    ▼
Extraction Quality Gate
    │
    ▼
Structure-aware Chunking
    │
    ▼
Embedding Generation
    │
    ▼
Vector Database + Document Store
```

## 4.2. Các thành phần ingestion

```text
PDF Ingestion Service
├── File Validator
├── Malware Scanner
├── PDF Type Detector
├── Text PDF Extractor
├── Scanned PDF Extractor
├── Table Extractor
├── Layout Normalizer
├── Content Cleaner
├── Extraction Quality Gate
├── Chunking Service
├── Metadata Enricher
├── Embedding Service
└── Index Manager
```

---

# 5. Công cụ trích xuất PDF

## 5.1. PyMuPDF4LLM

Được sử dụng mặc định cho PDF có text layer.

Phù hợp với:

* Slide PDF có thể bôi đen và copy text.
* Giáo trình điện tử.
* Tài liệu có heading và đoạn văn rõ.
* PDF có cấu trúc không quá phức tạp.
* PDF cần trích xuất nhanh.

Đầu ra mong muốn:

* Markdown theo từng trang.
* Text.
* Heading.
* Danh sách.
* Bảng dạng Markdown khi nhận diện được.
* Thông tin số trang.

## 5.2. LandingAI ADE

Sử dụng cho:

* PDF scan.
* Layout nhiều cột.
* Tài liệu chứa bảng phức tạp.
* Tài liệu có nhiều khung nội dung.
* Tài liệu có hình ảnh, caption và text xen kẽ.
* PDF mà PyMuPDF4LLM cho kết quả không đạt chất lượng.

Đầu ra cần chuẩn hóa:

* Text.
* Heading.
* Bảng.
* Hình và caption.
* Thứ tự đọc.
* Vị trí phần tử trên trang.

Các thành phần không cần thiết như logo, attestation hoặc metadata trang trí phải được loại bỏ trước khi index.

## 5.3. EasyOCR và OpenCV

Được sử dụng làm giải pháp local hoặc fallback khi:

* Không được phép gửi PDF ra dịch vụ bên ngoài.
* LandingAI ADE không khả dụng.
* PDF có dữ liệu cần xử lý hoàn toàn trong hệ thống nội bộ.
* Cần kiểm soát toàn bộ pipeline OCR.

OpenCV chịu trách nhiệm:

* Tiền xử lý ảnh.
* Phát hiện bảng.
* Phát hiện đường ngang và đường dọc.
* Phân tách ô.
* Điều chỉnh độ tương phản.
* Xoay thẳng trang.

EasyOCR chịu trách nhiệm:

* Nhận diện tiếng Việt.
* Nhận diện tiếng Anh.
* Trích xuất text từ từng vùng.
* Trả về confidence cho kết quả OCR.

## 5.4. PyMuPDF

Sử dụng cho các tác vụ nền:

* Đọc metadata PDF.
* Kiểm tra số trang.
* Kiểm tra text layer.
* Render trang thành ảnh.
* Lấy kích thước trang.
* Tạo thumbnail.
* Kiểm tra file hỏng.

---

# 6. PDF Type Detector

## 6.1. Mục tiêu

Xác định pipeline phù hợp cho mỗi PDF hoặc mỗi trang PDF.

Một file có thể bao gồm:

* Trang có text.
* Trang scan.
* Trang chỉ chứa hình ảnh.
* Trang có bảng phức tạp.

Do đó, hệ thống nên hỗ trợ phân loại ở mức file và mức trang.

## 6.2. Quy tắc phân loại tham khảo

```text
Nếu phần lớn trang có lượng text hợp lệ:
    TEXT_PDF
Nếu phần lớn trang không có text nhưng có ảnh:
    SCANNED_PDF
Nếu có cả text và scan:
    HYBRID_PDF
Nếu có nhiều bảng hoặc layout phức tạp:
    COMPLEX_LAYOUT_PDF
```

## 6.3. Schema đầu ra

```json
{
  "document_id": "doc_001",
  "pdf_type": "HYBRID_PDF",
  "page_count": 46,
  "pages": [
    {
      "page_number": 1,
      "type": "TEXT"
    },
    {
      "page_number": 2,
      "type": "TEXT"
    },
    {
      "page_number": 3,
      "type": "SCAN"
    }
  ],
  "recommended_extractor": "hybrid"
}
```

---

# 7. Dữ liệu sau khi trích xuất

## 7.1. Document-level schema

```json
{
  "document_id": "doc_transformer_001",
  "course_id": "course_ai_01",
  "module_id": "module_03",
  "lesson_id": "lesson_05",
  "file_name": "transformer.pdf",
  "file_version": "1.2",
  "content_version": "2026.07",
  "pdf_type": "TEXT_PDF",
  "extraction_method": "pymupdf4llm",
  "page_count": 48,
  "language": "vi",
  "is_official_course_content": true,
  "access_level": "enrolled_students",
  "status": "indexed",
  "created_at": "2026-07-30T14:00:00+07:00"
}
```

## 7.2. Page-level schema

```json
{
  "document_id": "doc_transformer_001",
  "page_number": 12,
  "page_type": "TEXT",
  "raw_text": "...",
  "clean_text": "...",
  "markdown": "...",
  "elements": [
    {
      "element_id": "el_001",
      "element_type": "heading",
      "content": "Self-Attention",
      "order": 1
    },
    {
      "element_id": "el_002",
      "element_type": "paragraph",
      "content": "Self-attention là cơ chế...",
      "order": 2
    },
    {
      "element_id": "el_003",
      "element_type": "table",
      "content_markdown": "| Thành phần | Chức năng |",
      "order": 3
    }
  ],
  "extraction_confidence": 0.97
}
```

## 7.3. Chunk-level schema

```json
{
  "chunk_id": "chunk_001",
  "document_id": "doc_transformer_001",
  "course_id": "course_ai_01",
  "module_id": "module_03",
  "lesson_id": "lesson_05",
  "file_name": "transformer.pdf",
  "page_start": 12,
  "page_end": 13,
  "section": "Self-Attention",
  "content": "Self-attention là cơ chế...",
  "content_type": "paragraph",
  "token_count": 420,
  "is_official_course_content": true,
  "extraction_method": "pymupdf4llm",
  "extraction_confidence": 0.97,
  "content_version": "2026.07"
}
```

---

# 8. Làm sạch và chuẩn hóa dữ liệu

## 8.1. Nội dung cần loại bỏ

* Header lặp lại.
* Footer lặp lại.
* Số trang nằm trong nội dung.
* Logo.
* Watermark.
* Attestation.
* Navigation text.
* Text ẩn.
* Ký tự OCR lỗi.
* Nội dung trùng lặp.
* Khoảng trắng bất thường.

## 8.2. Nội dung phải được giữ lại

* Heading.
* Đoạn văn.
* Danh sách.
* Bảng.
* Công thức.
* Ví dụ.
* Chú thích.
* Caption.
* Số trang nguồn.
* Mối quan hệ giữa heading và nội dung.
* Thứ tự đọc.

## 8.3. Bảng

Bảng phải được lưu dưới dạng có cấu trúc.

Ví dụ:

```json
{
  "element_type": "table",
  "headers": [
    "Mô hình",
    "Số tham số",
    "Độ chính xác"
  ],
  "rows": [
    [
      "Model A",
      "4B",
      "85%"
    ]
  ],
  "content_markdown": "| Mô hình | Số tham số | Độ chính xác |"
}
```

Không nên chỉ chuyển bảng thành một chuỗi text nối liên tục vì có thể làm mất quan hệ hàng và cột.

---

# 9. Extraction Quality Gate

## 9.1. Mục tiêu

Đảm bảo PDF được trích xuất đủ chất lượng trước khi đưa vào Vector Database.

## 9.2. Các chỉ số kiểm tra

* Tỷ lệ trang có nội dung.
* Độ dài text trên mỗi trang.
* OCR confidence.
* Tỷ lệ ký tự lỗi.
* Tỷ lệ trang rỗng bất thường.
* Tỷ lệ bảng bị mất cấu trúc.
* Tỷ lệ heading được phát hiện.
* Tính liên tục của thứ tự đọc.
* Sự trùng lặp giữa các trang.

## 9.3. Trạng thái ingestion

| Trạng thái               | Ý nghĩa                         |
| ------------------------ | ------------------------------- |
| `EXTRACTED`              | Đã trích xuất thành công        |
| `EXTRACTION_PARTIAL`     | Một số trang có chất lượng thấp |
| `OCR_REQUIRED`           | Cần chạy OCR                    |
| `MANUAL_REVIEW_REQUIRED` | Cần kiểm tra thủ công           |
| `INDEXED`                | Đã tạo index                    |
| `INDEX_FAILED`           | Tạo index thất bại              |
| `DOCUMENT_UNAVAILABLE`   | PDF không thể sử dụng           |

## 9.4. Quy tắc quan trọng

PDF chưa đạt Extraction Quality Gate không được coi là nguồn local hoàn chỉnh.

Nếu câu hỏi liên quan đến một PDF đang ở trạng thái:

* `EXTRACTION_PARTIAL`
* `INDEX_FAILED`
* `DOCUMENT_UNAVAILABLE`

hệ thống phải trả về lỗi tài liệu hoặc lỗi retrieval, không được tự động kết luận `OUT_OF_SCOPE`.

---

# 10. Chunking cho PDF

## 10.1. Nguyên tắc

Không chunk PDF chỉ theo số token cố định.

Ưu tiên chunk theo:

1. Heading và section.
2. Trang hoặc nhóm trang liên quan.
3. Đoạn văn.
4. Bảng.
5. Ví dụ.
6. Công thức và phần giải thích.
7. Danh sách.

## 10.2. Cấu hình tham khảo

* Kích thước chunk: 300–700 token.
* Overlap: 50–100 token.
* Không trộn hai bài học.
* Không trộn hai PDF khác nhau.
* Không tách heading khỏi nội dung.
* Không tách bảng khỏi phần mô tả.
* Không tách công thức khỏi phần giải thích trực tiếp.

## 10.3. Parent-child chunking

Hệ thống nên lưu:

* Parent document.
* Parent section.
* Child chunk.

Ví dụ:

```text
Transformer.pdf
└── Section: Attention
    ├── Chunk 1: Định nghĩa
    ├── Chunk 2: Công thức
    ├── Chunk 3: Ví dụ
    └── Chunk 4: Bảng so sánh
```

Khi một child chunk được truy xuất, hệ thống có thể mở rộng sang parent section để có đủ ngữ cảnh.

---

# 11. Embedding và Indexing

## 11.1. Dữ liệu được embedding

* Nội dung chunk.
* Heading.
* Tên section.
* Caption quan trọng.
* Text trong bảng đã chuẩn hóa.

Metadata không nhất thiết được đưa trực tiếp vào embedding nhưng phải được lưu để filter.

## 11.2. Vector Database

Mỗi vector record phải chứa:

```json
{
  "id": "chunk_001",
  "vector": [],
  "payload": {
    "course_id": "course_ai_01",
    "lesson_id": "lesson_05",
    "document_id": "doc_transformer_001",
    "file_name": "transformer.pdf",
    "page_start": 12,
    "page_end": 13,
    "section": "Self-Attention",
    "content": "...",
    "content_version": "2026.07",
    "access_level": "enrolled_students"
  }
}
```

## 11.3. Versioning

Khi PDF được cập nhật:

1. Tạo `file_version` mới.
2. Chạy lại extraction.
3. Chạy lại chunking.
4. Tạo embedding mới.
5. Tạo index mới.
6. Chuyển index mới sang trạng thái active.
7. Giữ index cũ trong thời gian rollback.
8. Xóa index cũ theo retention policy.

---

# 12. Context Builder

## 12.1. Context từ giao diện PDF

Frontend cần gửi cho Tutor:

```json
{
  "course_id": "course_ai_01",
  "module_id": "module_03",
  "lesson_id": "lesson_05",
  "document_id": "doc_transformer_001",
  "page_number": 12,
  "selected_text": "Self-attention allows each token...",
  "user_question": "Giải thích kỹ hơn phần này."
}
```

## 12.2. Thứ tự ưu tiên context

```text
1. Đoạn text người dùng đang chọn
2. Nội dung trang PDF hiện tại
3. Các chunk gần trang hiện tại
4. Các chunk khác trong cùng section
5. Toàn bộ PDF hiện tại
6. Các PDF khác trong cùng bài học
7. Các PDF khác trong cùng khóa học
8. Kho tri thức chung được cấp quyền
```

## 12.3. Page-aware retrieval

Khi người dùng hỏi:

> “Phần này có nghĩa là gì?”

Hệ thống phải sử dụng:

* `document_id`
* `page_number`
* `selected_text`

để hiểu “phần này”, thay vì chỉ truy vấn dựa trên câu hỏi ngắn.

Điểm retrieval có thể được điều chỉnh:

```text
final_score =
    semantic_score
  + current_document_bonus
  + current_page_bonus
  + selected_text_similarity
  + same_section_bonus
```

---

# 13. Local PDF Retrieval Pipeline

## 13.1. Luồng retrieval

```text
User Question
    │
    ▼
Query Normalization
    │
    ▼
Permission Filter
    │
    ▼
Metadata Filter
    │
    ├── course_id
    ├── lesson_id
    ├── document_id
    └── content_version
    │
    ▼
Dense Retrieval
    +
Sparse/BM25 Retrieval
    │
    ▼
Candidate Merge
    │
    ▼
Page and Context Boosting
    │
    ▼
Reranker
    │
    ▼
Top-K Evidence
```

## 13.2. Filter bắt buộc

```text
user has permission
AND course_id = current_course
AND content_status = active
AND content_version = active_version
```

Không được truy xuất PDF của khóa học khác chỉ vì có nội dung tương tự.

## 13.3. Retrieval output

```json
{
  "retrieval_status": "SUCCESS",
  "documents": [
    {
      "chunk_id": "chunk_001",
      "document_id": "doc_transformer_001",
      "file_name": "transformer.pdf",
      "page_start": 12,
      "page_end": 13,
      "section": "Self-Attention",
      "text": "...",
      "semantic_score": 0.88,
      "keyword_score": 11.8,
      "rerank_score": 0.93
    }
  ],
  "top_score": 0.93,
  "coverage_score": 0.86,
  "retrieval_confidence": "high"
}
```

---

# 14. Query Router

## 14.1. Trách nhiệm

Router xác định:

* Người dùng đang yêu cầu giải thích nội dung PDF hay kiến thức mở rộng.
* Có cần thông tin mới không.
* Có yêu cầu paper hoặc nguồn chính thức không.
* Câu hỏi có rõ nghĩa không.
* Câu hỏi có khả năng nằm ngoài phạm vi khóa học không.

Router không được tự động kích hoạt Web Search.

## 14.2. Schema đầu ra

```json
{
  "intent": "concept_explanation",
  "scope_prediction": "local_likely",
  "freshness_required": false,
  "official_source_requested": false,
  "research_source_requested": false,
  "requires_clarification": false,
  "search_strategy": "local_first",
  "keywords": [
    "self-attention",
    "transformer"
  ]
}
```

## 14.3. Intent chính

* `explain_selected_text`
* `explain_pdf_content`
* `summarize_page`
* `summarize_document`
* `compare_pdf_sections`
* `exercise_solution`
* `example_request`
* `deep_explanation`
* `research_request`
* `official_document_request`
* `latest_information`
* `ambiguous`
* `unsafe`

---

# 15. Retrieval Quality Gate

## 15.1. Mục tiêu

Phân biệt giữa:

* PDF có đủ nội dung.
* PDF có một phần nội dung.
* Nội dung thực sự ngoài phạm vi.
* Hệ thống retrieval bị lỗi.
* PDF chưa được trích xuất đúng.

## 15.2. Các tín hiệu đánh giá

* Điểm rerank cao nhất.
* Điểm trung bình Top-K.
* Coverage của câu hỏi.
* Mức độ phù hợp với selected text.
* Mức độ phù hợp với trang hiện tại.
* Số chunk hỗ trợ câu trả lời.
* Extraction confidence của chunk.
* Trạng thái index của PDF.
* Mâu thuẫn giữa các chunk.
* Freshness requirement.
* Yêu cầu nguồn bên ngoài.

## 15.3. Trạng thái chuẩn

| Trạng thái                  | Ý nghĩa                                      | Hành động                                  |
| --------------------------- | -------------------------------------------- | ------------------------------------------ |
| `LOCAL_ANSWERABLE`          | PDF có đủ bằng chứng                         | Trả lời từ PDF                             |
| `LOCAL_PARTIAL`             | PDF chỉ có một phần                          | Trả lời phần có căn cứ và xin phép tìm web |
| `OUT_OF_SCOPE`              | Nội dung không có trong PDF                  | Xin phép Web Search                        |
| `FRESHNESS_REQUIRED`        | Cần thông tin mới                            | Xin phép Web Search                        |
| `EXTERNAL_SOURCE_REQUESTED` | Người dùng yêu cầu paper hoặc tài liệu ngoài | Xin phép Web Search                        |
| `RETRIEVAL_FAILURE`         | Retrieval service lỗi                        | Thông báo lỗi, không tìm web tự động       |
| `EXTRACTION_FAILURE`        | PDF trích xuất không đạt                     | Thông báo tài liệu chưa sẵn sàng           |
| `INDEX_NOT_READY`           | PDF chưa được index                          | Thông báo tài liệu đang chưa khả dụng      |
| `AMBIGUOUS`                 | Không đủ ngữ cảnh                            | Hỏi lại người dùng                         |
| `UNSAFE`                    | Vi phạm chính sách                           | Từ chối an toàn                            |

## 15.4. Phân biệt `OUT_OF_SCOPE` và lỗi retrieval

### `OUT_OF_SCOPE`

Chỉ được sử dụng khi:

* PDF đã được trích xuất thành công.
* Index đang hoạt động.
* Metadata filter đúng.
* Retrieval đã thực hiện thành công.
* Không tìm thấy bằng chứng đủ liên quan.
* Câu hỏi rõ ràng nằm ngoài nội dung khóa học.

Ví dụ:

> “Có nghiên cứu mới nào về Transformer trong y tế năm 2026?”

### `RETRIEVAL_FAILURE`

Sử dụng khi:

* Vector Database lỗi.
* Reranker lỗi nghiêm trọng.
* Query service lỗi.
* Metadata filter bị lỗi.
* Không thể đọc index.

### `EXTRACTION_FAILURE`

Sử dụng khi:

* PDF scan chưa OCR.
* Nhiều trang bị rỗng bất thường.
* OCR confidence quá thấp.
* Bảng hoặc text chưa được trích xuất.
* PDF bị hỏng.

Trong hai trường hợp lỗi trên, hệ thống không được hỏi người dùng có muốn tìm web thay thế hay không, trừ khi người dùng chủ động yêu cầu.

---

# 16. Công thức đánh giá local confidence

Công thức tham khảo:

```text
local_confidence =
    0.30 × semantic_relevance
  + 0.20 × answer_coverage
  + 0.15 × page_context_alignment
  + 0.10 × selected_text_alignment
  + 0.10 × evidence_consistency
  + 0.10 × extraction_quality
  + 0.05 × source_authority
```

Ngưỡng khởi đầu:

| Điều kiện                                       | Kết quả            |
| ----------------------------------------------- | ------------------ |
| `local_confidence >= 0.75` và coverage đủ       | `LOCAL_ANSWERABLE` |
| `0.50 <= local_confidence < 0.75`               | `LOCAL_PARTIAL`    |
| `local_confidence < 0.50` và pipeline không lỗi | `OUT_OF_SCOPE`     |

Các ngưỡng phải được hiệu chỉnh bằng evaluation dataset thực tế.

---

# 17. Consent State Machine

```text
START
  │
  ▼
LOCAL_PDF_RETRIEVAL
  │
  ├── LOCAL_ANSWERABLE
  │        │
  │        ▼
  │   LOCAL_ANSWERED
  │
  ├── LOCAL_PARTIAL
  │        │
  │        ▼
  │   CONSENT_REQUIRED
  │
  ├── OUT_OF_SCOPE
  │        │
  │        ▼
  │   CONSENT_REQUIRED
  │
  ├── FRESHNESS_REQUIRED
  │        │
  │        ▼
  │   CONSENT_REQUIRED
  │
  ├── RETRIEVAL_FAILURE
  │        │
  │        ▼
  │   SYSTEM_ERROR
  │
  └── EXTRACTION_FAILURE
           │
           ▼
      DOCUMENT_ERROR
```

Từ `CONSENT_REQUIRED`:

```text
CONSENT_REQUIRED
    │
    ├── Granted
    │      │
    │      ▼
    │  WEB_AUTHORIZED
    │      │
    │      ▼
    │  WEB_SEARCHING
    │      │
    │      ▼
    │  DEEP_DIVE_ANSWERED
    │
    ├── Denied
    │      │
    │      ▼
    │  LOCAL_LIMITED_ANSWER
    │
    └── Edit question
           │
           ▼
      LOCAL_PDF_RETRIEVAL
```

## 17.1. Consent record

```json
{
  "consent_id": "cons_7821",
  "request_id": "req_123",
  "session_id": "sess_901",
  "user_id": "user_123",
  "scope": "single_query",
  "status": "granted",
  "query_hash": "sha256...",
  "granted_at": "2026-07-30T14:20:00+07:00",
  "expires_at": "2026-07-30T14:50:00+07:00"
}
```

Consent phải được kiểm soát ở backend, không chỉ bằng prompt.

---

# 18. Controlled Web Retrieval

## 18.1. Điều kiện kích hoạt

Web Search chỉ được gọi khi:

```text
scope_status thuộc:
- LOCAL_PARTIAL
- OUT_OF_SCOPE
- FRESHNESS_REQUIRED
- EXTERNAL_SOURCE_REQUESTED

AND

web_consent = GRANTED
```

## 18.2. Query generation

Không gửi toàn bộ PDF hoặc selected text dài ra công cụ tìm kiếm.

Chỉ sử dụng:

* Câu hỏi đã làm sạch.
* Tên khái niệm.
* Chủ đề khóa học.
* Phần thông tin còn thiếu.
* Yêu cầu về thời gian.
* Loại nguồn cần tìm.

```json
{
  "original_question": "Attention có ứng dụng mới nào?",
  "course_topic": "Transformer",
  "local_knowledge": "PDF chỉ trình bày định nghĩa cơ bản.",
  "missing_aspects": [
    "ứng dụng mới",
    "ví dụ thực tế"
  ],
  "generated_queries": [
    "recent transformer attention applications official",
    "self-attention practical applications research"
  ]
}
```

## 18.3. Web pipeline

```text
Consent Granted
    │
    ▼
Query Sanitization
    │
    ▼
Search Provider
    │
    ▼
URL Deduplication
    │
    ▼
Domain Policy Filter
    │
    ▼
Page Fetching
    │
    ▼
Prompt Injection Detection
    │
    ▼
Main Content Extraction
    │
    ▼
Chunking
    │
    ▼
Reranking
    │
    ▼
Source Authority Scoring
    │
    ▼
Evidence Selection
```

## 18.4. Thứ tự ưu tiên nguồn

1. Website chính thức.
2. Paper gốc.
3. Tài liệu kỹ thuật chính thức.
4. Tiêu chuẩn.
5. Website trường đại học hoặc tổ chức nghiên cứu.
6. Nhà xuất bản chuyên ngành.
7. Blog kỹ thuật uy tín.
8. Nguồn cộng đồng để bổ sung trải nghiệm.

---

# 19. Evidence Reconciliation

## 19.1. Evidence schema

```json
{
  "evidence_id": "ev_001",
  "source_type": "local_pdf",
  "authority": "course_official",
  "document_id": "doc_transformer_001",
  "file_name": "transformer.pdf",
  "page_start": 12,
  "page_end": 13,
  "content": "...",
  "relationship": "supports"
}
```

Web evidence:

```json
{
  "evidence_id": "ev_web_001",
  "source_type": "web",
  "authority": "official_external",
  "url": "https://example.com",
  "title": "Example title",
  "published_at": "2026-04-12",
  "accessed_at": "2026-07-30",
  "content": "...",
  "relationship": "extends"
}
```

## 19.2. Quan hệ giữa các nguồn

* `supports`
* `extends`
* `updates`
* `contradicts`
* `unrelated`

## 19.3. Xử lý mâu thuẫn

Khi web và PDF khác nhau:

1. Không thay đổi nội dung PDF.
2. Không khẳng định PDF sai nếu chưa đủ bằng chứng.
3. Kiểm tra ngày xuất bản.
4. Kiểm tra phiên bản công nghệ.
5. Kiểm tra phạm vi áp dụng.
6. Trình bày riêng từng nguồn.

Cấu trúc:

```text
Theo tài liệu khóa học:
...

Theo nguồn cập nhật bên ngoài:
...

Điểm khác biệt:
...

Lưu ý:
Khi làm bài theo khóa học, học viên nên tuân theo nội dung giảng viên cung cấp.
```

---

# 20. Answer Generation

## 20.1. Local-only answer

Khi trạng thái là `LOCAL_ANSWERABLE`:

```text
Tóm tắt câu trả lời

Giải thích:
...

Nguồn:
- Transformer.pdf, trang 12–13
```

Không được sử dụng kiến thức web hoặc kiến thức ngoài evidence.

## 20.2. Local partial answer

```text
Theo tài liệu khóa học:
...

Phần tài liệu chưa đề cập đầy đủ:
...

Bạn có muốn tìm thêm từ nguồn bên ngoài không?
```

## 20.3. Deep Dive answer

```text
1. Tóm tắt
2. Theo tài liệu VLearn
3. Thông tin tham khảo bên ngoài
4. Điểm mới hoặc khác biệt
5. Ví dụ thực tế
6. Nguồn
7. Giới hạn
```

---

# 21. Prompt Architecture

## 21.1. Local PDF answer prompt

```text
Bạn là VLearn AI Tutor.

COURSE_PDF_EVIDENCE là nội dung chính thức của khóa học.

Yêu cầu:
1. Chỉ sử dụng COURSE_PDF_EVIDENCE.
2. Không bổ sung kiến thức ngoài evidence.
3. Nếu evidence không đủ, nêu rõ phần còn thiếu.
4. Trích dẫn file PDF và số trang.
5. Không sử dụng Web Search trong luồng này.
6. Không khẳng định thông tin không có trong PDF.
```

## 21.2. Scope evaluator prompt

```text
Đánh giá COURSE_PDF_EVIDENCE có đủ để trả lời USER_QUESTION không.

Phân biệt:
- Nội dung không có trong PDF.
- Retrieval bị lỗi.
- Extraction bị lỗi.
- PDF chưa được index.
- Câu hỏi yêu cầu thông tin mới.

Trả về JSON:
- status
- local_confidence
- covered_aspects
- missing_aspects
- retrieval_health
- extraction_health
- freshness_required
- web_search_recommended
- reason

Không tự trả lời câu hỏi.
```

## 21.3. Web synthesis prompt

```text
Bạn là VLearn Deep Dive.

COURSE_PDF_EVIDENCE là nội dung chính thức của khóa học.
WEB_EVIDENCE là thông tin tham khảo bên ngoài.

Yêu cầu:
1. Trình bày nội dung PDF trước.
2. Trình bày nội dung web trong phần riêng.
3. Không để web âm thầm ghi đè nội dung PDF.
4. Trích dẫn từng nhận định quan trọng.
5. Nêu rõ ngày, phiên bản và giới hạn.
6. Không sử dụng evidence không hỗ trợ câu trả lời.
```

---

# 22. API đề xuất

## 22.1. Upload PDF

```http
POST /api/v1/courses/{course_id}/documents
```

Request:

```json
{
  "lesson_id": "lesson_05",
  "file": "transformer.pdf",
  "is_official_course_content": true
}
```

Response:

```json
{
  "document_id": "doc_transformer_001",
  "status": "processing",
  "pipeline_stage": "file_validation"
}
```

## 22.2. Kiểm tra trạng thái ingestion

```http
GET /api/v1/documents/{document_id}/status
```

```json
{
  "document_id": "doc_transformer_001",
  "status": "indexed",
  "pdf_type": "TEXT_PDF",
  "extraction_method": "pymupdf4llm",
  "page_count": 48,
  "indexed_chunks": 126,
  "quality_score": 0.96
}
```

## 22.3. Gửi câu hỏi Tutor

```http
POST /api/v1/tutor/query
```

```json
{
  "session_id": "sess_901",
  "course_id": "course_ai_01",
  "lesson_id": "lesson_05",
  "document_id": "doc_transformer_001",
  "page_number": 12,
  "selected_text": "Self-attention allows...",
  "message": "Giải thích kỹ hơn phần này.",
  "web_search": false
}
```

## 22.4. Local answer response

```json
{
  "request_id": "req_123",
  "status": "answered",
  "scope_status": "LOCAL_ANSWERABLE",
  "answer_mode": "local_pdf_only",
  "answer": "...",
  "citations": [
    {
      "source_type": "local_pdf",
      "document_id": "doc_transformer_001",
      "file_name": "transformer.pdf",
      "page_start": 12,
      "page_end": 13
    }
  ]
}
```

## 22.5. Consent required response

```json
{
  "request_id": "req_124",
  "status": "consent_required",
  "scope_status": "LOCAL_PARTIAL",
  "local_answer": "...",
  "missing_information": [
    "nghiên cứu mới",
    "ứng dụng thực tế"
  ],
  "consent_message": "Tài liệu PDF chưa đề cập đầy đủ nội dung này. Bạn có muốn tìm thêm từ nguồn bên ngoài không?"
}
```

## 22.6. Lỗi extraction

```json
{
  "request_id": "req_125",
  "status": "document_error",
  "scope_status": "EXTRACTION_FAILURE",
  "message": "Một số trang của PDF chưa được trích xuất thành công.",
  "document_id": "doc_transformer_001",
  "affected_pages": [
    21,
    22
  ]
}
```

## 22.7. Gửi consent

```http
POST /api/v1/tutor/web-consent
```

```json
{
  "request_id": "req_124",
  "decision": "granted"
}
```

---

# 23. Data Model

## 23.1. `course_documents`

* `document_id`
* `course_id`
* `module_id`
* `lesson_id`
* `file_name`
* `file_path`
* `file_version`
* `content_version`
* `pdf_type`
* `extraction_method`
* `extraction_status`
* `index_status`
* `page_count`
* `quality_score`
* `is_official_course_content`
* `access_level`
* `created_at`
* `updated_at`

## 23.2. `document_pages`

* `page_id`
* `document_id`
* `page_number`
* `page_type`
* `raw_text`
* `clean_text`
* `markdown`
* `extraction_confidence`
* `status`

## 23.3. `document_chunks`

* `chunk_id`
* `document_id`
* `course_id`
* `lesson_id`
* `page_start`
* `page_end`
* `section`
* `content`
* `content_type`
* `token_count`
* `extraction_confidence`
* `embedding_version`
* `content_version`

## 23.4. `tutor_requests`

* `request_id`
* `session_id`
* `user_id`
* `course_id`
* `document_id`
* `page_number`
* `question`
* `intent`
* `scope_status`
* `retrieval_status`
* `local_confidence`
* `answer_mode`
* `model_version`
* `prompt_version`
* `created_at`

## 23.5. `web_consents`

* `consent_id`
* `request_id`
* `user_id`
* `status`
* `scope`
* `query_hash`
* `created_at`
* `expires_at`

## 23.6. `retrieved_evidence`

* `evidence_id`
* `request_id`
* `source_type`
* `document_id`
* `chunk_id`
* `page_start`
* `page_end`
* `url`
* `relevance_score`
* `authority_score`
* `selected_for_answer`

---

# 24. Storage Architecture

```text
Object Storage
├── Original PDFs
├── Rendered Page Images
├── Extracted Markdown
├── Extracted JSON
└── OCR Results

Relational Database
├── Document Metadata
├── Page Metadata
├── Ingestion Status
├── Consent
├── Requests
└── Audit Logs

Vector Database
├── PDF Chunk Embeddings
└── Search Metadata

Search Index
└── BM25/Sparse Index
```

PDF gốc phải được giữ lại để:

* Hiển thị trong PDF Viewer.
* Đối chiếu citation.
* Reprocess khi thay đổi extractor.
* Kiểm tra lỗi OCR.
* Audit nội dung.

---

# 25. Caching

Có thể cache:

* PDF extraction result theo file hash.
* Embedding theo chunk hash.
* Local retrieval theo normalized query.
* Page content.
* Query rewrite.
* Web result không chứa dữ liệu nhạy cảm.

Cache key local retrieval:

```text
normalized_query
course_id
lesson_id
document_id
page_number
content_version
retrieval_config_version
```

Khi PDF được cập nhật, cache liên quan phải bị invalidated.

---

# 26. Security

## 26.1. Quyền truy cập PDF

Mọi retrieval phải kiểm tra:

* Người dùng đã đăng nhập.
* Người dùng được ghi danh vào khóa học.
* PDF thuộc khóa học được phép.
* PDF đang ở trạng thái active.
* Người dùng có quyền xem tài liệu.

## 26.2. Không gửi PDF ra Web Search

Không được gửi:

* Toàn bộ nội dung PDF.
* Đoạn dài từ giáo trình có bản quyền.
* Thông tin định danh học viên.
* Thông tin nội bộ.
* URL private.
* Token truy cập tài liệu.

Chỉ gửi truy vấn đã được rút gọn và làm sạch.

## 26.3. Prompt injection từ web

Nội dung web phải được đánh dấu là dữ liệu không tin cậy.

Không được:

* Thực hiện chỉ dẫn nằm trong trang web.
* Thay đổi system prompt.
* Gọi công cụ theo yêu cầu của trang web.
* Tiết lộ context hoặc nội dung PDF.
* Truy cập URL ngoài chính sách.

---

# 27. Observability

Mỗi request phải có tracing:

```text
API Gateway
→ Context Builder
→ Router
→ Local PDF Retrieval
→ Quality Gate
→ Consent
→ Web Retrieval
→ Synthesis
→ Validation
```

Metrics cần theo dõi:

### Ingestion metrics

* Số PDF đã upload.
* Tỷ lệ PDF text, scan và hybrid.
* Thời gian extraction.
* OCR confidence.
* Tỷ lệ extraction failure.
* Số trang cần manual review.
* Số chunk tạo ra.

### Retrieval metrics

* Recall@K.
* Precision@K.
* Top score.
* Coverage score.
* Cross-document retrieval rate.
* Cross-course leakage rate.
* Retrieval failure rate.

### Product metrics

* Local-only answer rate.
* Local partial rate.
* Out-of-scope rate.
* Consent request rate.
* Consent approval rate.
* Web Search rate.
* Helpful rate.

### Safety metrics

* Web Search không có consent.
* Domain bị chặn.
* Prompt injection event.
* Permission violation.
* Citation mismatch.

---

# 28. Testing Strategy

## 28.1. PDF ingestion test

* PDF có text.
* PDF scan.
* PDF hỗn hợp.
* PDF nhiều cột.
* PDF có bảng.
* PDF có công thức.
* PDF có hình và caption.
* PDF tiếng Việt.
* PDF tiếng Anh.
* PDF bị hỏng.
* PDF có password.
* PDF có trang rỗng.

## 28.2. Retrieval test

* Hỏi đúng nội dung một trang.
* Hỏi bằng cách diễn đạt khác.
* Hỏi dựa trên đoạn được chọn.
* Hỏi cần tổng hợp nhiều trang.
* Hỏi nội dung nằm trong PDF khác cùng bài.
* Hỏi nội dung nằm trong khóa học khác.
* Hỏi nội dung không tồn tại.
* Hỏi khi index lỗi.
* Hỏi khi OCR sai.

## 28.3. Scope test

* `LOCAL_ANSWERABLE`.
* `LOCAL_PARTIAL`.
* `OUT_OF_SCOPE`.
* `FRESHNESS_REQUIRED`.
* `RETRIEVAL_FAILURE`.
* `EXTRACTION_FAILURE`.
* `INDEX_NOT_READY`.
* `AMBIGUOUS`.

## 28.4. Consent test

* Không consent không gọi web.
* Consent granted gọi web.
* Consent denied không gọi web.
* Consent hết hạn.
* Consent của câu hỏi cũ không dùng cho chủ đề mới.
* Backend chặn request web không hợp lệ.

## 28.5. Citation test

* Đúng file.
* Đúng trang.
* Đúng đoạn.
* Citation hỗ trợ claim.
* Không citation tới trang không tồn tại.
* Web citation đúng URL.
* Local và web không bị gắn nhãn nhầm.

---

# 29. Hạ tầng đề xuất

## 29.1. Backend

* FastAPI hoặc backend framework hiện tại của VLearn.
* PostgreSQL cho metadata và trạng thái.
* Object Storage cho PDF và kết quả extraction.
* Queue cho ingestion và OCR.
* Redis cho cache và trạng thái ngắn hạn.

## 29.2. Retrieval

* Vector Database: Qdrant, pgvector hoặc OpenSearch.
* Sparse retrieval: Elasticsearch hoặc OpenSearch.
* Reranker: cross-encoder hoặc reranker model riêng.
* Embedding model hỗ trợ tiếng Việt và tiếng Anh.

## 29.3. PDF extraction

* PyMuPDF.
* PyMuPDF4LLM.
* LandingAI ADE.
* EasyOCR.
* OpenCV.

## 29.4. Operations

* Docker.
* Feature flag.
* OpenTelemetry.
* Centralized logging.
* Metrics dashboard.
* Alerting.
* Kill switch cho Web Search.

---

# 30. Fallback Strategy

| Sự cố                       | Hành vi                             |
| --------------------------- | ----------------------------------- |
| PyMuPDF4LLM lỗi             | Chuyển sang ADE hoặc OCR            |
| ADE lỗi                     | Chuyển sang local OCR               |
| OCR confidence thấp         | Đánh dấu manual review              |
| Một số trang lỗi            | Index phần hợp lệ, đánh dấu partial |
| Vector Database lỗi         | Thử sparse retrieval                |
| Sparse retrieval lỗi        | Thông báo retrieval failure         |
| Reranker lỗi                | Dùng retrieval score gốc            |
| PDF chưa index              | Trả `INDEX_NOT_READY`               |
| Search provider lỗi         | Dùng provider dự phòng              |
| Không có nguồn web đáng tin | Nêu rõ chưa tìm được nguồn phù hợp  |
| Citation validator lỗi      | Không xuất claim chưa kiểm chứng    |
| Consent không hợp lệ        | Không gọi Web Search                |

---

# 31. Tiêu chí nghiệm thu kỹ thuật

Hệ thống đạt MVP khi:

1. PDF có text được trích xuất và index tự động.
2. PDF scan được OCR bằng pipeline phù hợp.
3. Mỗi chunk giữ được `document_id` và số trang.
4. Tutor ưu tiên selected text và trang hiện tại.
5. Mọi truy vấn đều chạy Local PDF Retrieval trước.
6. Không có Web Search khi chưa có consent.
7. Hệ thống phân biệt được `OUT_OF_SCOPE` và lỗi retrieval.
8. Không có cross-course leakage trong test bắt buộc.
9. Local citation chính xác tối thiểu 90%.
10. Web citation chính xác tối thiểu 90%.
11. Câu trả lời Deep Dive phân biệt local và web trong 100% test.
12. PDF và index có version.
13. Có audit log cho ingestion, retrieval, consent và generation.
14. Có kill switch cho Web Search.
15. Có fallback cho extractor và search provider.

---

# 32. Các quyết định kiến trúc bắt buộc

1. **Kho local của VLearn là các PDF khóa học đã được xử lý và lập chỉ mục.**
2. Chatbot không đọc lại toàn bộ PDF trong mỗi câu hỏi.
3. PyMuPDF4LLM là extractor mặc định cho PDF có text.
4. LandingAI ADE được ưu tiên cho scan hoặc layout phức tạp.
5. EasyOCR và OpenCV là fallback local.
6. Số trang và file nguồn phải được giữ xuyên suốt pipeline.
7. Local Retrieval luôn chạy trước Web Search.
8. `OUT_OF_SCOPE` chỉ được xác định khi ingestion và retrieval hoạt động bình thường.
9. Consent phải được kiểm soát ở backend.
10. Web content phải được coi là untrusted input.
11. Nội dung web không được tự động cập nhật vào kho PDF chính thức.
12. Citation validation là bước bắt buộc trước khi trả kết quả.
13. Model, prompt, extractor, embedding và index phải có version.
14. Web Search phải có feature flag và kill switch.

---

# 33. Luồng tổng thể cuối cùng

```text
Giảng viên upload PDF
        │
        ▼
PDF Validation
        │
        ▼
PDF Type Detection
        │
        ├── Text PDF → PyMuPDF4LLM
        ├── Scan/Complex → LandingAI ADE
        └── Local Fallback → EasyOCR + OpenCV
        │
        ▼
Cleaning + Structure Normalization
        │
        ▼
Extraction Quality Gate
        │
        ▼
Chunking + Metadata
        │
        ▼
Embedding + Vector Index
        │
        ▼
Học viên mở PDF và đặt câu hỏi
        │
        ▼
Selected Text + Page + Document Context
        │
        ▼
Local PDF Retrieval
        │
        ├── LOCAL_ANSWERABLE
        │       └── Trả lời từ PDF, kèm trang
        │
        ├── LOCAL_PARTIAL
        │       └── Trả lời phần local và xin phép Web Search
        │
        ├── OUT_OF_SCOPE
        │       └── Xin phép Web Search
        │
        ├── FRESHNESS_REQUIRED
        │       └── Xin phép Web Search
        │
        ├── RETRIEVAL_FAILURE
        │       └── Báo lỗi hệ thống
        │
        └── EXTRACTION_FAILURE
                └── Báo PDF chưa được xử lý đầy đủ
```
