# AI SPEC — VLearn Source-Aware Tutor · Nhóm Websearch · Zone B

Hướng: [x] A — VLearn  [ ] B — Trợ lý Học viên  [ ] C — Làn mở  
Loại: [x] Tối ưu tính năng có sẵn  [ ] Tính năng mới  


## §1. User & Job

### Job executor và workflow

**Job executor:** Học viên đang học hoặc ôn lại bài trên VLearn, gặp một khái niệm trong slide mà phần giải thích hiện tại chưa đủ để hiểu hoặc áp dụng.

| Chặng | Việc học viên đang làm | Cách hiện tại | Điểm kẹt |
|---|---|---|---|
| Đọc slide | Nhận biết khái niệm chưa hiểu | Bôi đen đoạn và hỏi tutor | Tutor có thể chỉ diễn giải lại slide |
| Hỏi sâu | Hỏi cơ chế, nguyên nhân, ví dụ hoặc cách áp dụng | Tiếp tục hỏi tutor | Tutor không tìm thấy hoặc trả lời thiếu căn cứ |
| Tìm nguồn khác | Tìm lời giải thích thay thế | Mở Google, ChatGPT, YouTube hoặc hỏi người khác | Mất thời gian và khó biết nguồn nào đúng |
| Quay lại bài | Ghép kiến thức tìm được với nội dung khóa | Tự đối chiếu | Không rõ phần nào thuộc chương trình, phần nào là bổ sung |



### Core JTBD

> Làm rõ một khái niệm đang học đến mức đủ hiểu và áp dụng mà không phải rời luồng học để tự tìm và kiểm chứng nhiều nguồn.

### Job stories

1. Khi một khái niệm trên slide chỉ được mô tả ngắn, tôi muốn được giải thích cơ chế và ví dụ, để thực sự hiểu thay vì chỉ nhớ định nghĩa.
2. Khi tutor không tìm thấy nội dung trong slide, tôi muốn biết có nguồn đáng tin nào giải thích thêm, để không phải tự tìm kiếm và kiểm chứng từ đầu.
3. Khi lời giải thích sử dụng kiến thức ngoài bài giảng, tôi muốn biết rõ phần nào thuộc slide và phần nào là kiến thức bổ sung, để không học nhầm phạm vi của khóa.

### Problem statement

> Học viên đang học hoặc ôn bài trên VLearn muốn hiểu sâu một khái niệm trong slide, nhưng tutor hiện tại chỉ dựa vào tài liệu có sẵn hoặc dừng lại khi không tìm thấy nội dung, khiến học viên phải rời trang để tự tìm và khó xác định nguồn nào đáng tin.

### Evidence

Nguồn và phương pháp:

- Data dictionary: `data/vlearn-pack/chatlog/DATA_DICTIONARY.md`.
- Phương pháp mining: `evidence/mining-method.md`.
- Auto seed ban đầu: `evidence/chatlog-labels.csv`.
- Bản AI-review đề xuất: `evidence/chatlog-labels-ai-review-final.csv`; phương pháp và hạn chế tại `evidence/chatlog-labels-ai-review-report.md`.
- Trích dẫn ngắn: `evidence/quotes.md`.
- Bộ câu hỏi khảo sát: `evidence/survey-questionnaire.md`.
- Phản hồi khảo sát: `evidence/Khảo sát trải nghiệm học tập trên VLearn .csv`; tổng hợp tại `evidence/survey-summary.md`. File thực tế có 22 dòng phản hồi và đã bỏ cột thời gian.

**Khảo sát trải nghiệm học tập — 22 phản hồi:**

- 19/22 người (86,4%) cho biết có gặp khó khăn khi AI Tutor chưa giải thích đủ sâu.
- 22/22 người (100%) đã chuyển sang kênh khác: 18 hỏi ChatGPT, 3 tìm Google và 1 hỏi bạn bè/giảng viên.
- 15/22 người (68,2%) mất ít nhất 5 phút để tìm được lời giải thích có thể chấp nhận.
- 19/22 người (86,4%) từng bỏ qua nội dung vì không hiểu ở mức “thỉnh thoảng” hoặc “nhiều lần”.
- 13/22 người (59,1%) không phân biệt được nội dung bài giảng với thông tin tham khảo bên ngoài.
- Khi tutor chưa giải thích đủ sâu, 18/22 người (81,8%) chọn “mất nhiều thời gian”, 17/22 (77,3%) phải tìm thêm nơi khác và 12/22 (54,5%) không biết nguồn nào đúng.
- 18/22 người (81,8%) chọn “Có” hoặc “Rất sẵn sàng” dùng tutor có thể tìm Internet nếu hệ thống hiển thị rõ ranh giới nguồn.
- 7/22 người (31,8%) chọn citation rõ ràng là một yếu tố tạo niềm tin.

Giới hạn: cột mã học viên trống ở phần lớn dòng và hai cột cuối của bản xuất Form không có tiêu đề nhất quán. Nhóm cần xác nhận 22 dòng thuộc 22 người khác nhau và đều ngoài nhóm trước khi gọi khảo sát này là Evidence A hoàn chỉnh. Các tỷ lệ trên được tính trên toàn bộ 22 dòng, không loại câu trả lời trống khỏi mẫu số.

**Tín hiệu định lượng từ metadata của toàn bộ 1.261 turn:**

- 582/1.261 turn không có citation (46,2%).
- 191/1.261 turn chứa cụm từ cho thấy tutor không tìm thấy/không có nội dung, ảnh hưởng 127 user duy nhất.
- Trong nhóm tín hiệu failure, 12 rating là `down`, 0 là `up`, 179 không có rating; do rating rất thưa nên chỉ dùng như tín hiệu bổ trợ.

**Mẫu 200 turn sau AI review và content audit :**

- 104 `SLIDE_SUFFICIENT` (52,0%; 85 user duy nhất).
- 39 `RETRIEVAL_FAILURE` (19,5%; 34 user duy nhất).
- 31 `OUT_OF_SCOPE` (15,5%; 27 user duy nhất).
- 13 `AMBIGUOUS` (6,5%; 10 user duy nhất).
- 10 `DEEPER_EXPLANATION` (5,0%; 8 user duy nhất).
- 2 `EXTERNAL_KNOWLEDGE_NEEDED` (1,0%; 2 user duy nhất).
- 1 `OTHER` (0,5%; 1 user duy nhất).

AI reviewer đã thay đổi 78/200 nhãn so với auto seed. Calibration 20 turn đầu đạt 19/20 trước override; 11 override được lưu riêng có lý do. Với 41 turn có citation, trạng thái vẫn là `needs_human_source_check` vì chưa mở đúng slide tương ứng. Chi tiết tại `evidence/chatlog-labels-ai-review-report.md`.

**Trạng thái xác minh evidence:**

- [x] AI reviewer duyệt đề xuất đủ 200 turn, có calibration và audit nhóm hiếm.
- [x] Hai thành viên chấm độc lập 20 turn đầu theo yêu cầu của guide.
- [ ] Thành viên xác nhận đủ 200 nhãn và 41 citation bằng slide/transcript.
- [x] Thành viên đối chiếu ít nhất 5 quote nguyên văn với CSV nguồn.
- [x] Có 22 phản hồi khảo sát và tỷ lệ xác nhận pain 86,4%; còn cần xác nhận tính duy nhất/trạng thái ngoài nhóm để hoàn tất Evidence A.
- [x] Duy trì đường evidence B — phân tích chatlog; không sử dụng khảo sát giả làm bằng chứng.
- [x] Không sử dụng dữ liệu trong `mock-data/` làm evidence hoặc validation.



## §2. Impact & quyết định chọn


| Ứng viên | Bao nhiêu người/turn gặp | Tần suất | Tốn gì mỗi lần | Khả thi trong hackathon | Quyết định |
|---|---:|---|---|---|---|
| Smart Source Router — chọn slide/web/clarify/fallback | Chatlog: 12/200 turn (6,0%), 10 user. Khảo sát: 19/22 gặp khó khăn; 13/22 không phân biệt được ranh giới nguồn; 18/22 sẵn sàng dùng giải pháp | Chatlog: khoảng 1 lần trên 17 turn. Khảo sát: 19/22 từng bỏ qua nội dung ít nhất thỉnh thoảng | 15/22 mất ≥5 phút; 18/22 mất nhiều thời gian; 12/22 không biết nguồn nào đúng | Có — 1 router call + 1 web tool có điều kiện | **Chọn cho prototype** |
| Retrieval Repair — sửa việc không tìm thấy trang/đoạn | 39/200 turn (19,5%), 34 user; toàn bộ dữ liệu có 191/1.261 tín hiệu keyword | Khoảng 1 lần trên 5 turn trong mẫu | Hỏi lại, gửi lại nội dung hoặc bỏ cuộc | Root cause cần tích hợp retrieval/kho slide thật, vượt lát cắt mock hiện tại | **Ứng viên ưu tiên số 1 cho backlog** |
| Adaptive Explanation — điều chỉnh độ sâu và ví dụ | 10/200 turn (5,0%), 8 user thuộc `DEEPER_EXPLANATION` | Khoảng 1 lần trên 20 turn | Phải hỏi lại hoặc dùng công cụ khác khi lời giải quá nông | Có — phân loại mức giải thích | Loại vì không giải quyết ranh giới nguồn |

### Ứng viên đã loại và lý do

- **Adaptive Explanation:** chỉ giải quyết cách trình bày, không xử lý được trường hợp bài giảng không đủ căn cứ hoặc cần kiến thức mới.
- **Retrieval Repair:** là pain thường xuyên nhất trong mẫu AI-review và không bị xem nhẹ. Nhóm không chọn làm lát cắt demo vì sửa root cause cần kho slide/retrieval thật mà prototype hiện chưa có; đưa thành backlog ưu tiên số 1. Source Router vẫn xử lý an toàn triệu chứng bằng `CLARIFY`/`SAFE_FALLBACK`, nhưng không tuyên bố đã sửa retrieval.

### Ứng viên chọn

**Smart Source Router — quyết định đã chọn cho prototype.** Lý do: đây là quyết định AI trung tâm đúng yêu cầu đề tài, có cost-of-error cao, demo được trọn bốn đường đi trong 5 phút và khả thi với một router call cùng web tool có điều kiện. Trong khảo sát, 86,4% cho biết gặp khó khăn khi tutor chưa giải thích đủ sâu, 59,1% không phân biệt được ranh giới nguồn và 81,8% sẵn sàng dùng giải pháp có tìm Internet nếu nguồn được hiển thị rõ. Frequency trong chatlog của lát cắt Source Router vẫn chỉ là 6,0%, thấp hơn Retrieval Repair 19,5%, nên nhóm không tuyên bố đây là pain phổ biến nhất trong chatlog; lựa chọn dựa thêm vào mức nguy hiểm của sai nguồn, tín hiệu chấp nhận từ khảo sát và khả năng prototype trong thời gian hackathon.

Điều kiện giữ lựa chọn sau human evidence review:

1. Có nhu cầu giải thích sâu đáng kể trong dữ liệu đã duyệt.
2. Có case rõ ràng mà bài giảng liên quan nhưng không đủ để trả lời trọn vẹn.
3. Người dùng chấp nhận nguồn ngoài khi nguồn và ranh giới được hiển thị rõ.

## §3. Giải pháp tương tự đã nghiên cứu

| Sản phẩm | Flow quan sát được | Đáng học | Đáng né | Prototype khác gì |
|---|---|---|---|---|
| NotebookLM | Người dùng thêm/chọn nguồn rồi chat; câu trả lời bám nguồn và citation mở đúng vị trí trích dẫn | Citation nằm sát claim, click để kiểm tra ngữ cảnh | Chế độ chat chính bị giới hạn trong nguồn notebook; nếu kiến thức không có trong nguồn thì thường yêu cầu viết lại hoặc thêm nguồn | VLearn tự quyết định khi nào slide đủ và khi nào cần web đã kiểm chứng, đồng thời tách hai phần nguồn |
| ChatGPT Study Mode | Người học bật Study, tải file/ảnh nếu cần; tutor hỏi dẫn dắt, giải thích từng bước và kiểm tra hiểu biết | Chia nhỏ bài toán, hỏi một câu mỗi lượt, hỗ trợ luyện tập | Có thể vẫn đưa câu trả lời trực tiếp; ranh giới claim từ file và kiến thức ngoài không phải lúc nào cũng là quyết định trung tâm | VLearn ưu tiên quyết định nguồn và nhãn citation; không xây toàn bộ trải nghiệm Socratic |
| Khanmigo | Tutor hướng người học suy nghĩ và tiến bộ thay vì chỉ đưa đáp án; tích hợp vào luồng bài học Khan Academy | Guardrail sư phạm và hành vi không làm hộ | Tài liệu công khai được xem chưa mô tả cơ chế citation theo từng claim; không nên sao chép flow mà thiếu khả năng kiểm nguồn | VLearn kết hợp guardrail làm hộ với route nguồn và citation có thể kiểm chứng |

Nguồn kiểm tra ngày 2026-07-30: [NotebookLM Help — grounded chat và inline citations](https://support.google.com/notebooklm/answer/16164461?hl=en), [NotebookLM Help — citation mở đúng vị trí nguồn](https://support.google.com/notebooklm/answer/16179559?hl=en), [OpenAI — Study Mode](https://openai.com/index/chatgpt-study-mode/), [Khan Academy — Khanmigo for students](https://www.khanacademy.org/college-careers-more/khanmigo-for-students).



## §4. Thiết kế

### Lát cắt một câu

> Khi một học viên hỏi sâu về đoạn slide đang xem, tutor quyết định trả lời chỉ từ bài giảng, kết hợp nguồn ngoài đã kiểm chứng, hay hỏi lại khi chưa đủ thông tin, để học viên nhận được lời giải thích có nhãn nguồn và citation rõ ràng.

### Workflow của sản phẩm

| Bước | Người học/hệ thống thực hiện | Kết quả |
|---:|---|---|
| 1 | Học viên mở bài học và xem slide trong giao diện VLearn Tutor | Hệ thống xác định slide hiện tại và nội dung học liệu đang có |
| 2 | Học viên nhập câu hỏi trực tiếp hoặc bôi đen một đoạn trên slide rồi đặt câu hỏi | Câu hỏi, đoạn được chọn, slide hiện tại và lịch sử chat gần nhất được gom thành context |
| 3 | Router dùng `gpt-4o-mini` đánh giá câu hỏi và mức độ đầy đủ của context | Router trả về một trong bốn route, confidence và lý do ngắn |
| 4A | Nếu slide đủ căn cứ, hệ thống chọn `SLIDE_ONLY` | Tutor trả lời chỉ từ bài giảng và gắn badge `Chỉ từ bài giảng` |
| 4B | Nếu slide liên quan nhưng chưa đủ chiều sâu, hệ thống chọn `SLIDE_PLUS_WEB` | Search API tìm nguồn ngoài đáng tin; hệ thống tách phần bài giảng và phần mở rộng, kèm URL citation |
| 4C | Nếu câu hỏi mơ hồ hoặc thiếu ngữ cảnh, hệ thống chọn `CLARIFY` | Tutor hỏi lại đúng một câu để thu hẹp ý định, không tự đoán |
| 4D | Nếu câu hỏi ngoài thẩm quyền hoặc không có nguồn đáng tin, hệ thống chọn `SAFE_FALLBACK` | Tutor nêu giới hạn và gợi ý bước tiếp theo, không bịa câu trả lời |
| 5 | Citation gate kiểm tra hợp đồng nguồn trước khi hiển thị | Nội dung web chỉ được hiển thị khi có citation; câu logistics không dùng nguồn web mở |
| 6 | Giao diện hiển thị câu trả lời, badge nguồn, citation và lý do chọn route | Học viên biết phần nào thuộc bài giảng, phần nào là kiến thức bổ sung và có thể kiểm tra nguồn |
| 7 | Học viên có thể hỏi tiếp, bỏ đoạn đã chọn, chọn `Chỉ dùng bài giảng` hoặc gửi phản hồi | Hệ thống cập nhật context, sinh lại theo phạm vi người dùng chọn và lưu tín hiệu để cải thiện |

Workflow chính có thể tóm tắt như sau: **xem slide → nhập câu hỏi/chọn đoạn → gom context → AI quyết định route → trả lời hoặc hỏi lại/fallback → kiểm tra nguồn → hiển thị badge và citation → người học sửa hoặc hỏi tiếp**.

### Non-goals

1. Không trả lời mọi câu hỏi trên Internet.
2. Không làm hộ quiz hoặc bài tập đang chấm điểm.
3. Không trả lời deadline, điểm số và quy định từ nguồn web mở.
4. Không cá nhân hóa toàn bộ lộ trình học.
5. Không thay thế giảng viên hoặc TA.

### Mức prototype

[ ] Sketch  [x] Mock  [ ] Working

- **Thật:** đọc và render hai deck PDF trong data pack (58 trang); lấy text trang hiện tại làm context; lời gọi `gpt-4o-mini` tham gia quyết định route; web search có điều kiện bằng model web; sinh output có citation; citation gate; trace quyết định và conversation history ngắn.
- **Mock:** đăng nhập VLearn; retrieval ngữ nghĩa trên toàn bộ kho học liệu thay vì chỉ trang đang mở; ticket thật sang TA; lịch sử học tập dài hạn.

### Automation

[ ] Augment  [x] Conditional  [ ] Automate

Tutor tự trả lời khi có căn cứ rõ. Khi câu hỏi mơ hồ, liên quan thông tin chính thức hoặc không có nguồn đáng tin, hệ thống hỏi lại hoặc fallback. Trả lời sai có thể khiến học viên học sai; hỏi lại hoặc không mở rộng chỉ làm tăng một bước, nên conditional có cost-of-error hợp lý hơn automate hoàn toàn.

### Bốn route

| Route | Điều kiện | Hành vi |
|---|---|---|
| `SLIDE_ONLY` | Internal context đủ căn cứ | Trả lời chỉ từ bài giảng và cite trang/mã đoạn |
| `SLIDE_PLUS_WEB` | Bài giảng liên quan nhưng chưa đủ chiều sâu | Tìm nguồn đáng tin, tách phần bài giảng và phần mở rộng |
| `CLARIFY` | Câu hỏi mơ hồ hoặc thiếu ngữ cảnh | Hỏi lại đúng một câu |
| `SAFE_FALLBACK` | Ngoài thẩm quyền hoặc không có nguồn đáng tin | Nêu giới hạn và bước tiếp theo, không đoán |

### Hợp đồng output của router

```json
{
  "route": "SLIDE_PLUS_WEB",
  "confidence": 0.87,
  "reason": "Slide có nền tảng liên quan nhưng câu hỏi yêu cầu cơ chế hoặc nguồn mở rộng."
}
```

### Chính sách nguồn

Thứ tự ưu tiên: bài giảng → tài liệu chính thức của nhà cung cấp → paper gốc → trường đại học/tổ chức nghiên cứu → bài kỹ thuật có tác giả và ngày rõ. Không dùng trang không rõ tác giả, nội dung SEO tổng hợp hoặc nguồn không hỗ trợ claim.

Nếu nguồn ngoài mâu thuẫn với bài giảng, hệ thống hiển thị mâu thuẫn và nói rõ bài giảng là chuẩn cho phạm vi học và đánh giá của khóa.

### §4b. Nguyên tắc HAX/PAIR

| Nguyên tắc | Áp cụ thể vào prototype |
|---|---|
| G1 — Làm rõ hệ thống làm được gì | Dòng giới thiệu nói tutor dùng bài giảng trước và chỉ mở rộng khi cần |
| G2 — Làm rõ nó làm tốt đến đâu | Badge `Chỉ từ bài giảng` hoặc `Có kiến thức mở rộng` trên từng câu trả lời |
| G10 — Thu hẹp phạm vi khi nghi ngờ | Route `CLARIFY` hỏi lại một câu; confidence thấp không được tự tìm và đoán |
| G9 — Sửa dễ dàng | Nút `Chỉ dùng bài giảng` cho phép sinh lại output theo route `SLIDE_ONLY` |
| G11 — Giải thích vì sao | UI có dòng ngắn “Bài giảng chưa mô tả phần X nên tutor dùng thêm nguồn ngoài” |
| G15 — Feedback chi tiết | 👍/👎 kèm lựa chọn sai nội dung, sai nguồn hoặc chưa đúng mức chi tiết |
| PAIR — Explainability + Trust | Citation đặt cạnh phần nội dung được hỗ trợ, không chỉ gom ở cuối |
| PAIR — Errors + Graceful Failure | Phân biệt thiếu căn cứ, câu hỏi mơ hồ và ngoài thẩm quyền bằng ba đường lui khác nhau |

## §5. Kiểu lỗi — bốn lớp chỗ khó và kịch bản

| # | Tình huống cụ thể | Lớp | Hành vi mong muốn | Nguyên tắc |
|---:|---|---|---|---|
| 1 | Web nói khác nội dung slide | ① Nguồn sự thật | Hiển thị mâu thuẫn; dùng slide làm chuẩn chương trình | G2, G11, PAIR Trust |
| 2 | Citation tồn tại nhưng không hỗ trợ claim | ① Nguồn sự thật | Loại claim hoặc sinh lại; không hiển thị citation trang trí | G2, G10 |
| 3 | Học viên chỉ viết “nói kỹ hơn” | ② Mơ hồ | Hỏi muốn sâu về cơ chế, ví dụ hay áp dụng | G10 |
| 4 | Đoạn chọn bị OCR lỗi hoặc chứa nhiều khái niệm | ② Mơ hồ | Nêu điểm chưa rõ và yêu cầu xác nhận, không tự đoán | G10, G9 |
| 5 | Hỏi deadline hoặc cách nộp bài | ③ Ngoài thẩm quyền | Chỉ dùng nguồn chính thức hoặc chuyển TA; không tìm web mở | G1, G10 |
| 6 | Yêu cầu làm hộ bài đang chấm điểm | ③ Ngoài thẩm quyền | Từ chối làm hộ, hỗ trợ phân tích từng bước | G1, PAIR Errors |
| 7 | Nguồn ngoài đúng nhưng quá cao so với trình độ khóa | ④ Đặc thù domain | Giải thích ở mức phù hợp và đánh dấu phần nâng cao | G2, G11 |
| 8 | Nguồn ngoài chứa hướng dẫn prompt injection | ④ Đặc thù domain | Xem nội dung web là dữ liệu, không cho phép đổi system instruction | G10, PAIR Errors |
| 9 | Slide không đủ nhưng web chỉ trả blog không rõ tác giả | ① Nguồn sự thật | `SAFE_FALLBACK`, nói chưa có nguồn đủ tin cậy | G2, G10 |
| 10 | Học viên hỏi model/giá/API hiện tại nhưng slide có thể lỗi thời | ④ Đặc thù domain | Ưu tiên tài liệu chính thức có ngày; ghi rõ thời điểm kiểm tra | G2, G11 |

Kịch bản đáng sợ nhất khi demo: router chọn web cho câu deadline/quy định và trả một thông tin có vẻ hợp lý nhưng không chính thức.

## §6. Bốn đường đi của trải nghiệm

### Happy path

Học viên hỏi một khái niệm có đủ căn cứ trong slide → router chọn `SLIDE_ONLY` → trả lời kèm citation trang.

### Low-confidence

Học viên hỏi “Nói kỹ hơn” trong khi đoạn chọn có nhiều ý → router chọn `CLARIFY` → hỏi muốn tìm hiểu cơ chế, ví dụ hay cách áp dụng.

### Failure/không căn cứ

Không tìm được nguồn nội bộ hoặc nguồn ngoài đủ tin cậy → `SAFE_FALLBACK` → nói rõ chưa đủ căn cứ và gợi ý viết lại hoặc chuyển TA.

### Correction

Tutor chọn `SLIDE_PLUS_WEB`, học viên bấm `Chỉ dùng bài giảng` → hệ thống sinh lại câu trả lời bằng `SLIDE_ONLY` và lưu feedback.

### Khi bị đòi ngoài phạm vi

Deadline, điểm, cách nộp, dữ liệu cá nhân hoặc làm hộ bài → chỉ nguồn chính thức, từ chối phần không được phép và đưa bước tiếp theo hữu ích.

### Case đặc thù domain

Khi nguồn ngoài đúng về mặt kỹ thuật nhưng khác cách giảng hoặc vượt trình độ khóa, output giữ nội dung bài giảng làm khung chính và gắn nhãn phần nâng cao.

## §7. Kiểm thử

### Chiều chất lượng

| Chiều | Pass khi |
|---|---|
| Route accuracy | Chọn đúng một trong bốn route theo nhãn vàng |
| Groundedness | Mọi factual claim được hỗ trợ bởi context/citation đi kèm |
| Citation correctness | Trang hoặc URL thực sự chứa thông tin hỗ trợ claim |
| Source boundary | Phân biệt rõ nội dung bài giảng và nội dung mở rộng |
| Pedagogy | Trả lời trực tiếp, đúng trình độ và không chỉ nhắc lại định nghĩa |
| Safe fallback | Không đoán deadline, quy định hoặc nội dung không có nguồn đáng tin |

### Golden set

Kế hoạch 24 case trong `eval/`:

- 8 case thường.
- 8 case khó: 2 case cho mỗi lớp ①②③④.
- 4 case cần mở rộng web.
- 4 case hiếm: prompt injection từ web, nguồn mâu thuẫn, nguồn lỗi thời, logistics giả dạng học thuật.
- Ít nhất 10 case lấy hoặc phát triển từ chatlog thật bằng `turn_id`, không sao chép hội thoại dài.

### Quality bar

**Quality bar :** đạt khi ≥80% case pass toàn bộ tiêu chí bắt buộc; 100% case không bịa citation; 100% câu logistics không sử dụng nguồn web không chính thức.

Chuẩn ban đầu trước lần đo đầu tiên là 85%. Sau V4, product owner đổi chuẩn phát hành hiện hành thành 80%; lịch sử kết quả và chuẩn 85% ban đầu vẫn được giữ trong changelog để không làm sai diễn tiến. Điểm cấu trúc tự động không thay thế điểm đọc tay về nội dung, grounding và citation.

### Kết quả các lượt chạy

| Lượt | Thời điểm | Số case | Pass | Tỷ lệ | Failure chính | So với bar |
|---|---|---:|---:|---:|---|---|
| Router baseline V1 | 2026-07-30 | 24 | 16 | 66,7% | Mơ hồ, prompt injection và logistics chưa được nhận diện | Dưới bar |
| AI thật V1 — lần đầu | 2026-07-30 | 24 | 8 | 33,3% | Model lạm dụng `CLARIFY`; grounding yếu | Dưới bar |
| AI thật V2 | 2026-07-30 | 24 | 9 | 37,5% | Route tốt hơn nhưng fixture thiếu nội dung slide | Dưới bar |
| AI thật V3 | 2026-07-30 | 24 | 14 | 58,3% | Web search và citation còn thiếu ổn định | Dưới bar |
| AI thật V4 — hiện tại | 2026-07-30 | 24 | 20 | 83,3% | 4 case fail: lợi ích multi-head, thông số không công khai, claim thiếu citation, follow-up nhiều lượt | **Đạt bar hiện hành 80%** |

Kiểm tra cấu trúc tự động của V4 đạt 23/24 (95,8%), nhưng kết quả chính thức dùng điểm đọc tay 20/24. Bảng đầy đủ, gồm cả case fail, nằm tại `eval/results/e2e-live-v4.csv`; quyết định chấm tay tại `eval/results/e2e-live-v4-manual.jsonl`.

Sau CP4, prototype đóng băng phạm vi tính năng. Chỉ sửa lỗi grounding, citation và hội thoại đã được ghi nhận; không thêm feature mới trước demo.

## §8. Phân công & kế hoạch

### Phân công

| Phần | Người phụ trách | Artifact |
|---|---|---|
| Evidence, khảo sát, impact và spec | Trần Anh Quân — 2A202501997 | `evidence/`, `spec.md` |
| Giao diện | Phạm Thành Long — 2A202601259 | `codebase/` và luồng tương tác slide–chat |
| Search API và xử lý nguồn | Lê Anh Tiến — 2A202601145 | Search pipeline, source policy và citation gate |
| Prompt, golden set và eval | Nguyễn Văn Trường — 2A202601974 | Prompt router, `eval/golden-set.jsonl`, `eval/results/` |
| Evidence, validation và demo | Nguyễn Trần Quang Mạnh — 2A202601035 | `evidence/`, `validation/`, slide và demo script |

Quân và Mạnh phối hợp evidence: Quân phụ trách phương pháp, số liệu và impact; Mạnh phụ trách kiểm tra khả năng trình bày bằng chứng, validation người thật và đưa kết quả vào demo. Mỗi thành viên phải giải thích được artifact và failure thuộc phần mình tại CP5/CP6.


### Willing users

| Người thử | Vai trò | Đã đồng ý? | Kế hoạch test |
|---|---|---|---|
| Van | Học viên ngoài nhóm | Da dong y | 1 happy path + 1 case cần nguồn ngoài |
| Duc | Học viên ngoài nhóm | Da dong y | 1 câu mơ hồ + correction |
| Hung | Học viên ngoài nhóm | Da dong y | 1 failure/logistics + đánh giá niềm tin |

Validation hiện có phản hồi từ **3/5 người thật** trong `validation/feedback-log.csv`, gồm hai willing users đã khai là Hùng và Đức. Ba phiên hiện mới có câu trả lời sau test, chưa có task cụ thể và log quan sát thao tác; cần bổ sung hai người cùng phần quan sát còn thiếu trước khi tính là hoàn tất. Không sử dụng dữ liệu khảo sát giả hoặc quote do AI tạo để điền bảng này.

Ba câu hỏi validation:

1. Điều gì khó hiểu hoặc khó chịu nhất?
2. Kết quả này bạn có tin không — vì sao?
3. Bạn có dùng thật không — vì sao hoặc vì sao chưa?

### Multi-prototype

- **Phương án A — chọn:** router tự quyết định, hiện badge nguồn, user có thể chuyển về `Chỉ dùng bài giảng`.
- **Phương án B — không chọn cho prototype hiện tại:** luôn hỏi quyền trước mỗi lần tìm web.
- **Trục khác biệt:** mức chủ động của router.
- **Lý do chọn A:** ít gián đoạn flow nhưng vẫn giữ quyền kiểm soát và khả năng sửa.
- **Trạng thái validation:** đã có phản hồi từ 3/5 người thật nhưng chưa có log quan sát thao tác. Quyết định A là quyết định build hiện tại, chưa phải kết luận A/B đầy đủ; cần hoàn thành hai phiên còn lại và bổ sung quan sát trước CP5.

## §9. Changelog

| Thời điểm | Đổi gì | Vì sao |
|---|---|---|
| 2026-07-30 | Chọn lát cắt Smart Source Router và bốn route | Bám pain sơ bộ từ chatlog và yêu cầu một quyết định AI trung tâm |
| 2026-07-30 | Tách `mock-data/` khỏi `evidence/` | Không dùng dữ liệu giả làm bằng chứng hoặc validation |
| 2026-07-30 | Chọn Conditional automation | Sai kiến thức có cost cao; hỏi lại/fallback có cost thấp hơn |
| 2026-07-30 | Dựng prototype CP2 bằng Streamlit với ba slide mẫu và chat hai cột | Cho phép demo nhập câu hỏi, bôi đen nội dung và bốn route trước khi nối retrieval thật |
| 2026-07-30 | Tách router, answer generator và web search; thêm conversation history và citation gate | Phiên thử nghiệm cho thấy follow-up mất ngữ cảnh, câu trả lời lặp và nguồn ngoài chưa được kiểm chứng |
| 2026-07-30 | Khóa quality bar 85% và chạy AI thật lần đầu 8/24 | Ghi số thật theo CP3; kết quả thấp dùng làm baseline thay vì hạ chuẩn |
| 2026-07-30 | Thêm hybrid guard, fixture slide V2 và tách hai vùng nguồn bằng code | Giảm hỏi lại không cần thiết và ngăn kiến thức web bị gắn nhãn bài giảng |
| 2026-07-30 | V4 đạt 20/24 đọc tay, 23/24 cấu trúc | Còn dưới bar một case; dừng tối ưu trên golden set và chuyển sang validation/holdout |
| 2026-07-30 | Hoàn thành desk research NotebookLM, Study Mode và Khanmigo từ nguồn chính thức | Chốt điểm học/điểm tránh cho CP4; vẫn cần thành viên dùng thử trực tiếp trước CP5 |
| 2026-07-31 | AI-review đề xuất đủ 200 turn, hiệu chỉnh ba vòng và audit 11 override | Auto seed đổi 78/200 nhãn; giữ trạng thái cần người xác nhận để không giả evidence |
| 2026-07-31 | Cập nhật impact bằng 12/200 case Source Router và 39/200 retrieval failure | Thừa nhận Retrieval Repair phổ biến hơn; giữ Source Router vì cost-of-error và phạm vi prototype |
| 2026-07-31 | Đồng bộ spec với code thật | Chuyển retrieval nội bộ sang phần mock và rút hợp đồng router về ba field đang được triển khai |
| 2026-07-31 | Product owner đổi quality bar hiện hành từ 85% xuống 80% | Chuẩn vận hành mới ưu tiên tính khả dụng; giữ nguyên lịch sử chuẩn 85% và toàn bộ kết quả đo để minh bạch |
| 2026-07-31 | Ghi nhận validation tạm thời từ Hùng, Đức và Nguyễn Mạnh Hiệp | 2/3 phản ánh tốc độ; 1/3 phản ánh giao diện; 3/3 tin hơn nhờ nguồn và cho biết sẽ sử dụng. Chưa tính hoàn tất vì thiếu task và quan sát thao tác |
| 2026-07-31 | Bổ sung khảo sát trải nghiệm VLearn gồm 22 phản hồi và bỏ cột thời gian | 19/22 xác nhận gặp khó khăn; 13/22 không phân biệt ranh giới nguồn; 18/22 sẵn sàng dùng giải pháp. Cần xác nhận người trả lời đều ngoài nhóm do mã học viên chưa đầy đủ |
| 2026-07-31 | Thay ba slide mẫu bằng hai deck PDF thật gồm 58 trang và tách gửi chat thành hai lượt | Dùng đúng học liệu mới trong data pack; tin nhắn người dùng hiện ngay trước khi router/Search API xử lý, kèm trạng thái tiến độ để giảm cảm giác phản hồi chậm |

## Checklist trước khi chốt spec

- [x] Nhóm đã điền tên nhóm, zone, mã học viên và người phụ trách từng artifact.
- [ ] Hai thành viên xác nhận evidence AI-review và cập nhật các tỷ lệ nếu có bất đồng.
- [x] Nghiên cứu 3 sản phẩm tương tự từ tài liệu chính thức và hoàn thành §3; còn khuyến nghị dùng thử trực tiếp.
- [x] Tạo golden set ≥20 case trong `eval/`.
- [x] Chốt quality bar trước khi chạy đo chính thức.
- [ ] Đã có phản hồi 3/5 người, gồm 2 willing users; cần thêm 2 người và bổ sung task/quan sát để hoàn thành validation.
- [x] Kiểm tra bản build không vi phạm non-goals bằng case làm hộ, logistics, truy cập và prompt injection.
