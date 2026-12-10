---
name: batch-image-recovery
description: Theo dõi, chẩn đoán và chạy tiếp lô dịch ảnh của Batch Image Translator trên Windows. Dùng khi Gemini không gửi prompt, mất lượt chat, trình duyệt tự đóng, app chờ can thiệp hoặc lô dừng giữa chừng.
---

# Khôi phục lô dịch ảnh

Mục tiêu là giữ kết quả hợp lệ, tiếp tục đúng ảnh còn thiếu và để lô tự chạy hết. Không khởi động một lô thứ hai trên cùng thư mục đầu ra.

## Xác định trạng thái thực

1. Xác nhận đúng máy, bản checkout, workflow, nhà cung cấp và thư mục đầu ra. Không suy từ tên sách hoặc máy dùng lần trước.
2. Đọc **log app**, **checkpoint** (nếu có) và **progress.csv** trong đúng thư mục đầu ra. Đối chiếu ảnh nguồn, bước hiện tại (chép, dịch, tạo ảnh) và thời điểm có tiến triển cuối. Bản ghi `done` riêng lẻ không đủ: phải có PNG đúng tên, đọc được và đúng với ảnh nguồn.
3. Nếu khoảng 60 giây không thấy tiến triển, dùng Computer Use xem **cả cửa sổ app và Chrome của đúng lô**. 60 giây là mốc kiểm tra, không phải hạn để hủy: bước tạo ảnh có thể lâu hơn. Nếu Chrome đã đóng, đọc log cuối trước khi mở lại. Nếu không nhìn được màn hình, nói rõ phần chưa xác minh; đừng suy diễn từ checkpoint cũ.

## Chọn cách xử lý

| Quan sát | Xử lý |
| --- | --- |
| Gemini đang phản hồi, hoặc tiến độ vẫn tăng | Để nguyên bản đang chạy, không đổi code hay khởi động lại giữa lô. |
| Lệnh còn trong đúng cuộc chat, nhưng phản hồi chưa được app ghi nhận | Không gửi lại. Nếu giao diện app yêu cầu kiểm tra thủ công, chỉ chọn **Tiếp tục** khi thấy đúng lệnh và đúng ảnh. Nếu cần mở lại, chỉ mở đúng cuộc chat đã xác định một lần rồi đối chiếu lại. |
| Log từng báo `prompt confirmed`, nhưng Chrome về trang chat trống hoặc lượt chat biến mất | Không coi là chưa gửi. Không bấm **Tiếp tục** khi chat còn trống và không gửi lại một cách mù quáng. Ghi ảnh đó là chưa hoàn tất, cho các ảnh sau chạy tiếp khi không còn tiến trình cũ, rồi đối chiếu và xử lý ảnh thiếu trong lượt riêng. |
| Trình duyệt mở nhưng không thấy lệnh được gửi, hoặc đã tự đóng | Kiểm tra đúng phiên, đúng tab và lỗi trên màn hình hoặc trong log. Nếu chưa biết lệnh vào chat hay chưa, giữ trạng thái chưa xác nhận; không tạo lượt trùng. Sửa nguyên nhân rồi mới chạy lại. |
| Hết hạn mức, cần đăng nhập/xác minh hoặc có cảnh báo bất thường | Ghi đúng lý do dừng. Không tự đổi tài khoản, vượt hạn mức hoặc bỏ qua màn hình xác minh. |

## Sửa và xác nhận chạy tiếp

- Với Gemini, dùng ô chat hiện có. Không bắt buộc tìm, bật hoặc đổi mô hình Neon. Nếu lỗi nằm ở Gemini, giữ luồng ChatGPT không đổi.
- Chỉ sửa khi lỗi đã xác định hoặc có bằng chứng tái hiện. Ưu tiên để lỗi tạm thời phục hồi có giới hạn; ảnh chưa xong phải được ghi nhận rõ, không đánh dấu `done`. Thêm kiểm thử hồi quy cho nhánh vừa sửa, nhất là trường hợp lệnh đã xác nhận rồi biến mất (không có lần gửi thứ hai).
- Trước khi chạy bản sửa, dừng lô cũ bằng nút **Dừng** nếu còn chạy, xác nhận nó đã kết thúc, rồi đóng app và mở lại bằng shortcut Desktop trỏ đến `app.pyw` của đúng repo. Không build EXE. Giữ cấu hình của lô và ảnh đã xong; nếu đổi điểm bắt đầu để chạy vượt qua một ảnh lỗi, lưu rõ ảnh đó còn thiếu ngoài phạm vi lô mới.
- Chỉ báo **đã chạy tiếp** khi có PNG mới hợp lệ và dòng trạng thái tương ứng trong `progress.csv`. Nếu cần chứng minh tự chạy hàng loạt, kiểm tra thêm việc app tự sang lô sau. Báo số ảnh đã xác nhận, ảnh còn thiếu và lỗi nào còn chặn; không báo từng ảnh nếu không cần.

Đọc [JOB_COMPLETION.md](../../../JOB_COMPLETION.md) khi cần xác định phạm vi job, chạy lại ảnh lỗi hoặc điều kiện tự sang batch.
