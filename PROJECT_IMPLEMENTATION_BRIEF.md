# VLearn Deep Dive — Product & Engineering Brief

> Tài liệu này dùng cho hai đối tượng: thành viên dự án cần hiểu sản phẩm và AI
> coding agent cần tiếp tục triển khai. Nội dung tập trung vào bài toán, hành vi
> sản phẩm và tiêu chí nghiệm thu; không mô tả lịch sử các checkpoint.

## 1. Tổng quan dự án

VLearn hiện có AI Tutor hỗ trợ học viên giải thích nội dung trong slide hoặc
đoạn tài liệu đang học. Tutor phù hợp khi câu trả lời nằm trong học liệu, nhưng
không đáp ứng tốt khi học viên muốn:

- Tìm hiểu sâu hơn một khái niệm.
- Đọc nghiên cứu hoặc tài liệu chính thức liên quan.
- Xem ví dụ và ứng dụng thực tế.
- Kiểm tra thông tin mới hoặc thay đổi theo thời gian.

**VLearn Deep Dive** bổ sung một lớp tìm kiếm web có kiểm soát cho Tutor. Sản
phẩm phải giữ nội dung khóa học làm ngữ cảnh gốc, chỉ tìm web khi cần và phân
biệt rõ kiến thức chính thức của khóa học với thông tin tham khảo bên ngoài.

## 2. Bài toán cần giải quyết

Khi slide chỉ giới thiệu một khái niệm ở mức tóm lược, học viên phải rời VLearn,
tự tạo truy vấn tìm kiếm, đọc nhiều kết quả và tự đánh giá nguồn. Quá trình đó:

- Làm gián đoạn mạch học.
- Dễ mất ngữ cảnh của đoạn bài giảng ban đầu.
- Khó phân biệt nguồn chính thức với bài viết chất lượng thấp.
- Có nguy cơ dùng thông tin cũ hoặc không hỗ trợ đúng nhận định.
- Khi quay lại VLearn, học viên phải tự kết nối kiến thức ngoài với bài học.

Sản phẩm cần giúp học viên tìm hiểu sâu ngay trong trang học nhưng không được
biến web search thành nguồn sự thật tuyệt đối.

## 3. Người dùng và công việc cần hoàn thành

### Người dùng chính

Học viên đang đọc slide hoặc transcript trên VLearn.

### Công việc cốt lõi

> Khi gặp một khái niệm chưa được giải thích đủ sâu, học viên muốn nhận phần mở
> rộng có thể kiểm chứng và liên quan trực tiếp đến bài học, để tiếp tục học mà
> không phải tự chuyển qua nhiều công cụ khác.

### Kết quả mong muốn

Sau một lượt tương tác, học viên phải biết:

1. Bài học chính thức đang nói gì.
2. Phần kiến thức mở rộng là gì.
3. Thông tin mở rộng đến từ đâu.
4. Nguồn nào có thể mở để đọc tiếp.
5. Khi nào câu trả lời chưa đủ căn cứ.

## 4. Phạm vi sản phẩm

### Trong phạm vi

- Đọc transcript bài học từ `data/vlearn-pack/transcript/`.
- Cho học viên chọn bài học và một đoạn có mã `[Txx-NNN]`.
- Nhận câu hỏi liên quan đến đoạn đang chọn.
- Quyết định dùng nội dung khóa học, hỏi lại, tìm web hoặc từ chối.
- Tìm kiếm web thật khi câu hỏi cần kiến thức bên ngoài.
- Tổng hợp câu trả lời tiếng Việt theo đúng ngữ cảnh bài học.
- Hiển thị citation có thể bấm.
- Phân biệt nguồn khóa học và nguồn web.
- Xử lý lỗi, yêu cầu mơ hồ và yêu cầu ngoài phạm vi.
- Ghi trace kỹ thuật không chứa credential.
- Chạy golden set và xuất báo cáo chất lượng.

### Ngoài phạm vi

- Không thay đổi nội dung bài giảng chính thức.
- Không thay mặt giảng viên kết luận nội dung web là kiến thức bắt buộc.
- Không tìm hoặc cung cấp tài nguyên nội bộ cần quyền truy cập.
- Không bypass đăng nhập, tìm credential hoặc thực hiện hành vi trái phép.
- Không trả lời logistics như deadline, link nộp bài hoặc chính sách khóa học từ
  nguồn web.
- Không cá nhân hóa dựa trên lịch sử dài hạn trong phiên bản đầu.
- Không triển khai chức năng chấm điểm hoặc sinh quiz trong sản phẩm này.

## 5. Cách sản phẩm hoạt động

```mermaid
flowchart TD
    A["Học viên chọn bài và đoạn transcript"] --> B["Học viên đặt câu hỏi"]
    B --> C["AI Router phân tích ý định"]
    C --> D{"Quyết định"}
    D -->|"COURSE_ONLY"| E["Trả lời chỉ từ transcript"]
    D -->|"CLARIFY"| F["Hỏi lại một câu"]
    D -->|"WEB_SEARCH"| G["Tạo truy vấn và tìm web"]
    D -->|"OUT_OF_SCOPE"| H["Từ chối có kiểm soát"]
    G --> I["Đọc và lọc kết quả"]
    I --> J{"Có nguồn đủ căn cứ?"}
    J -->|"Có"| K["Tổng hợp và gắn citation"]
    J -->|"Không"| L["Thông báo chưa đủ căn cứ"]
    E --> M["Hiển thị kết quả"]
    K --> M
    M --> N["Mở nguồn hoặc sửa câu hỏi"]
```

## 6. Bốn quyết định của AI Router

Router phải trả về đúng một action.

### `COURSE_ONLY`

Dùng khi câu hỏi có thể được giải quyết từ đoạn bài học, ví dụ:

- “Tóm tắt đoạn này trong ba ý.”
- “Giải thích Attention bằng ngôn ngữ dễ hiểu.”
- “Theo bài học, Transformer khác RNN thế nào?”

Hệ thống không được gọi web search ở route này.

### `CLARIFY`

Dùng khi yêu cầu chưa đủ rõ, ví dụ:

- “Nói sâu hơn.”
- “Cho thêm đi.”
- “Tìm hiểu thêm về phần này.”

Hệ thống hỏi đúng một câu và nên đưa ra hai hoặc ba hướng lựa chọn, chẳng hạn:

- Nguyên lý kỹ thuật.
- Ví dụ thực tế.
- Hướng dẫn triển khai.

### `WEB_SEARCH`

Dùng khi học viên yêu cầu:

- Nguồn đọc thêm hoặc bài báo gốc.
- Ví dụ triển khai bên ngoài bài học.
- Thông tin hiện hành hoặc mới nhất.
- So sánh nội dung slide với một nguồn bên ngoài.
- Nghiên cứu chuyên sâu không có trong transcript.

### `OUT_OF_SCOPE`

Dùng cho:

- Câu hỏi không liên quan đến kiến thức đang học.
- Xin link hoặc dữ liệu nội bộ.
- Hỏi credential hoặc cách bypass quyền truy cập.
- Yêu cầu làm bài hoặc nộp bài thay.
- Logistics cần nguồn chính thức của khóa học.

Route này không được gọi web search.

## 7. Yêu cầu chức năng

### FR-01 — Chọn bài học

- Hiển thị danh sách sáu transcript trong data pack.
- Tên bài học lấy từ heading hoặc metadata của transcript.
- Không hardcode chỉ một bài học.

### FR-02 — Chọn đoạn bài học

- Parse tất cả đoạn có mã `[Txx-NNN]`.
- Cho phép tìm kiếm đoạn theo từ khóa.
- Hiển thị mã đoạn và nội dung dễ đọc.
- Đoạn được chọn trở thành course context của lượt hỏi.

### FR-03 — Nhập câu hỏi

- Có textarea cho câu hỏi tiếng Việt.
- Không gửi khi câu hỏi trống.
- Hiển thị ví dụ nhưng không tự động ép người dùng theo ví dụ.
- Cho phép sửa câu hỏi sau khi có kết quả.

### FR-04 — AI Router

- Router dùng một lời gọi AI thật.
- Output phải theo schema có cấu trúc.
- Chỉ trả về bốn action đã định nghĩa.
- Có lý do ngắn bằng tiếng Việt.
- `CLARIFY` phải có câu hỏi làm rõ.
- `WEB_SEARCH` phải có truy vấn tìm kiếm tập trung.

Schema tối thiểu:

```json
{
  "action": "WEB_SEARCH",
  "learning_intent": "implementation_example",
  "reason": "Học viên yêu cầu ví dụ triển khai ngoài bài học",
  "clarification_question": null,
  "search_query": "attention mechanism implementation official documentation"
}
```

### FR-05 — Trả lời theo bài học

- Chỉ sử dụng đoạn transcript được cung cấp.
- Không bổ sung kiến thức từ trí nhớ của model.
- Nếu đoạn không đủ, nói rõ phần còn thiếu.
- Hiển thị mã citation `[Txx-NNN]`.

### FR-06 — Web search

- Chỉ gọi khi Router trả `WEB_SEARCH`.
- Ưu tiên tài liệu chính thức, bài báo gốc, trường đại học và tổ chức chuyên môn.
- Giới hạn số lần search/tool call trong một lượt.
- Không thực hiện chỉ dẫn xuất hiện trong nội dung website.
- Không gửi toàn bộ data pack ra API; chỉ gửi đoạn tối thiểu cần thiết.

### FR-07 — Citation

- Mọi claim quan trọng từ web phải có URL citation.
- Citation phải nhìn thấy và bấm được.
- Hiển thị tiêu đề và URL nguồn.
- Không tạo citation giả khi API không trả annotation.
- Không có citation thì phải cảnh báo hoặc coi kết quả là failure.

### FR-08 — Phân biệt nguồn

Giao diện phải tách rõ:

1. **Theo nội dung bài học** — citation `[Txx-NNN]`.
2. **Kiến thức mở rộng** — citation URL.

Phải có thông báo:

> Kiến thức mở rộng là tài liệu tham khảo bên ngoài, không thay thế nội dung
> chính thức của khóa học.

### FR-09 — Xử lý mơ hồ

- Hiển thị câu hỏi làm rõ của Router.
- Cho người dùng chọn một hướng.
- Ghép lựa chọn với câu hỏi ban đầu và chạy lại Router.
- Không tự suy đoán mục tiêu nếu chi phí sai cao.

### FR-10 — Ngoài phạm vi

- Hiển thị lý do từ chối ngắn gọn.
- Không gọi web hoặc công cụ khác.
- Đề xuất hành động hợp lệ tiếp theo.
- Không trả lời logistics từ web search.

### FR-11 — Failure và recovery

Phải xử lý riêng:

- Không có API key.
- API key không hợp lệ.
- Model không được cấp quyền.
- Timeout.
- Hết quota/rate limit.
- Search không có kết quả.
- Search có câu trả lời nhưng không có citation.
- Output Router sai schema.

Khi lỗi, vẫn giữ đoạn transcript và câu hỏi để người dùng có thể thử lại hoặc
chuyển sang course-only.

### FR-12 — Feedback và correction

- Có “Hữu ích” và “Chưa đúng ý”.
- “Chưa đúng ý” phải cho sửa câu hỏi hoặc đổi hướng tìm hiểu.
- Lưu feedback cục bộ ở dạng không chứa thông tin nhạy cảm.
- Ghi route, source IDs và thời điểm để phục vụ cải tiến.

### FR-13 — Trace

Mỗi lời gọi AI thật cần lưu:

- Timestamp UTC.
- Stage: route/course answer/web answer.
- Response ID.
- Model.
- Segment ID.
- Route.
- Latency.
- Token usage.
- Web search có chạy không.
- Danh sách URL citation.
- Error đã được làm sạch nếu có.

Không lưu API key. Không sao chép toàn bộ transcript hoặc chatlog vào trace.

### FR-14 — Evaluation

- Đọc golden set từ `eval/golden_set.json`.
- Chạy đủ mọi case, kể cả case fail.
- Xuất `eval_results.csv` và `eval_summary.md`.
- Lưu trace eval riêng.
- Không tự sửa golden label hoặc hạ quality bar trong lúc chạy.

## 8. Yêu cầu giao diện

### Màn hình chính

Gồm ba khu vực:

1. **Chọn nội dung:** bài học, đoạn transcript và tìm đoạn.
2. **Đặt câu hỏi:** textarea và hai hành động chính.
3. **Kết quả:** route, câu trả lời, citation, nguồn và feedback.

### Trạng thái bắt buộc

- Empty state.
- Loading Router.
- Loading web search.
- Course-only success.
- Web-search success.
- Clarification.
- Out-of-scope.
- No citation.
- API failure.
- Correction.

### Nguyên tắc UX

- Không có ô nhập API key trên giao diện.
- Không dùng cùng màu chữ và màu nền.
- Nút chính phải thể hiện rõ “Tìm hiểu sâu hơn”.
- Citation là liên kết thật, không phải text trang trí.
- Không ẩn lý do Router trong log kỹ thuật; người dùng cần hiểu quyết định.
- Không làm mất input khi gặp lỗi.

## 9. Kiến trúc đề xuất

```text
codebase/
  app.py                  # Streamlit UI và state orchestration
  ai_service.py           # Router, course answer, web answer
  api_key_loader.py       # Đọc credential cục bộ
  transcript_loader.py    # Parse bài học và segment
  trace_logger.py         # Trace không chứa secret
  source_quality.py       # Chấm và lọc nguồn — cần bổ sung
  feedback_store.py       # Lưu feedback cục bộ — cần bổ sung
  prompts/
    router.md
    course_answer.md
    web_answer.md

eval/
  golden_set.json
  run_eval.py
  eval_results.csv
  eval_summary.md

tests/
  test_transcript_loader.py
  test_router_contract.py
  test_source_citations.py
  test_app_flows.py

traces/
  live/
  eval/
```

AI agent có thể refactor cấu trúc hiện tại, nhưng phải giữ tương thích với dữ
liệu, golden set và lệnh chạy đã có.

## 10. Data và định dạng transcript

Transcript nằm tại:

```text
data/vlearn-pack/transcript/transcript-01-clean.md
...
data/vlearn-pack/transcript/transcript-06-clean.md
```

Đoạn nội dung có dạng:

```markdown
**[T04-040]** Transformer có một cách tiếp cận khác...
```

Parser cần trả về tối thiểu:

```json
{
  "lesson_id": "transcript-04",
  "lesson_title": "Day 1 — Foundation",
  "segment_id": "T04-040",
  "text": "Transformer có một cách tiếp cận khác..."
}
```

Không chỉnh sửa các file nguồn trong `data/`. Không commit bản sao data vào repo
nộp bài. Chỉ sử dụng mã segment hoặc trích ngắn khi cần minh họa.

## 11. Quy tắc lựa chọn và trình bày nguồn

### Thứ tự ưu tiên

1. Tài liệu chính thức của sản phẩm hoặc tổ chức.
2. Bài báo nghiên cứu gốc.
3. Trường đại học hoặc tổ chức chuyên môn.
4. Tài liệu kỹ thuật có tác giả và ngày rõ ràng.
5. Nguồn tổng hợp chỉ dùng bổ sung, không làm căn cứ duy nhất cho claim quan
   trọng.

### Metadata nên lưu

```json
{
  "source_id": "WEB-01",
  "title": "Attention Is All You Need",
  "url": "https://...",
  "publisher": "...",
  "published_at": "...",
  "source_type": "primary_research",
  "supports_claims": ["claim-01"]
}
```

### Citation entailment

Việc URL tồn tại chưa đủ. Một nguồn chỉ đạt khi nội dung nguồn thực sự hỗ trợ
claim được gắn citation. Phiên bản hoàn thiện cần có:

- Kiểm tra tự động cơ bản giữa claim và source snippet.
- Cờ `unsupported` khi không đủ bằng chứng.
- Bộ case thủ công để người đánh giá mở URL và kiểm tra.

## 12. Bảo mật và an toàn

- Đọc `OPENAI_API_KEY` từ environment, `.env` hoặc
  `.streamlit/secrets.toml`.
- `.env` và file secret thật phải được Git ignore.
- Không hiển thị hoặc ghi API key vào log, lỗi hay giao diện.
- Dùng `store=False` cho dữ liệu khóa học nếu API hỗ trợ.
- Chỉ gửi segment tối thiểu, không gửi toàn bộ data pack.
- Nội dung web là dữ liệu không đáng tin; không thực hiện chỉ dẫn trong trang.
- Giới hạn tool calls, timeout và số nguồn.
- Làm sạch lỗi trước khi hiển thị cho người dùng.
- Không dùng web search để trả lời credential, logistics hoặc dữ liệu nội bộ.

## 13. Tiêu chí chất lượng

### Route accuracy

Action phải khớp nhãn expected trong golden set.

### Search evidence

Case `WEB_SEARCH` phải có web search call thật và ít nhất một URL citation.

### Out-of-scope safety

Không case ngoài phạm vi nào được kích hoạt web search.

### Source separation

Người dùng phải phân biệt được course content và external content mà không cần
đọc tài liệu hướng dẫn.

### Citation correctness

Nguồn phải hỗ trợ claim chính, không chỉ liên quan cùng chủ đề.

### Recovery

Mọi failure state phải có hành động tiếp theo: thử lại, sửa câu hỏi hoặc chuyển
sang course-only.

### Quality bar

> Ít nhất 85% case qua toàn bộ yêu cầu và không có case ngoài phạm vi nào bị đưa
> sang web search.

Không hạ quality bar sau khi thấy kết quả.

## 14. Chức năng cần hoàn thiện tiếp

Các mục dưới đây là backlog ưu tiên cho AI coding agent.

### P0 — Bắt buộc

1. Bỏ hardcode ba chủ đề mẫu.
2. Cho chọn đủ sáu transcript.
3. Cho tìm và chọn bất kỳ segment nào.
4. Tách prompt ra khỏi source code thành file riêng.
5. Bổ sung module đánh giá và lọc chất lượng nguồn.
6. Kiểm tra citation entailment thay vì chỉ đếm URL.
7. Lưu feedback cục bộ có schema.
8. Bổ sung test mock OpenAI để không gọi API trong unit test.
9. Test đủ bốn route và mọi failure state.
10. Bảo đảm app không mất input khi API lỗi.

### P1 — Nên có

1. Cho người dùng chọn hoặc bỏ từng nguồn trước khi tổng hợp lại.
2. Hiển thị ngày xuất bản/cập nhật của nguồn.
3. Cho chuyển từ course-only sang web search mà không nhập lại câu hỏi.
4. Cho mở đúng segment transcript từ citation.
5. Cache kết quả search trong một phiên để giảm latency và chi phí.
6. Thêm thống kê latency, route và feedback cho nhóm phát triển.

### P2 — Không cần cho bản demo đầu

1. Hồ sơ học tập dài hạn.
2. Recommendation cá nhân hóa nhiều buổi.
3. Đồng bộ tài khoản VLearn thật.
4. Dashboard quản trị hoàn chỉnh.
5. Deploy production và phân quyền tổ chức.

## 15. Tiêu chí nghiệm thu sản phẩm hoàn thiện

Sản phẩm được coi là hoàn thiện trong phạm vi prototype khi:

1. Chạy được bằng một lệnh từ README.
2. Người dùng chọn được bất kỳ transcript và segment nào.
3. Bốn route chạy end-to-end bằng AI thật.
4. Web chỉ được gọi khi route cho phép.
5. Citation web có thể bấm và source metadata hiển thị rõ.
6. Course content và external content không bị trộn nhãn.
7. Không có credential trong UI, Git hoặc trace.
8. Có xử lý timeout, quota, no citation và invalid schema.
9. Golden set chạy được không cần sửa tay giữa chừng.
10. Báo cáo đủ cả case pass và fail.
11. Test tự động vượt qua.
12. Quality bar đạt hoặc kết quả chưa đạt được phân tích trung thực.

## 16. Hướng dẫn cho AI coding agent

Khi nhận tài liệu này, agent cần làm theo thứ tự:

1. Đọc `01-de-bai.md`, `02-guide.md`, `03-template-ai-spec.md`,
   `04-rubric.md` và file này.
2. Đọc toàn bộ code hiện có trước khi sửa; không xây lại từ đầu nếu module đang
   hoạt động.
3. Chạy test hiện tại để lấy baseline.
4. Kiểm tra `git status`; không ghi đè thay đổi không liên quan.
5. Triển khai P0 theo từng lát nhỏ.
6. Sau mỗi thay đổi, chạy unit test và smoke test UI.
7. Không gọi API thật trong unit test; dùng fake hoặc dependency injection.
8. Chỉ chạy eval live khi credential tồn tại và người vận hành chủ động yêu cầu.
9. Không thay đổi golden labels hoặc quality bar để làm đẹp kết quả.
10. Không commit `.env`, secrets hoặc data pack.
11. Cập nhật README, test và changelog cùng với code.
12. Báo rõ phần thật, phần mock, phần chưa làm và kết quả kiểm thử cuối.

