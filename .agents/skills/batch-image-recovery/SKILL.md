---
name: batch-image-recovery
description: Theo dõi, chẩn đoán và chạy tiếp lô dịch ảnh của Free-of-Charges-Books-Translator trên Windows. Dùng khi Gemini không gửi prompt, mất lượt chat, trình duyệt tự đóng, app chờ can thiệp hoặc lô dừng giữa chừng.
---

# Khôi phục lô dịch ảnh

Mục tiêu là giữ kết quả hợp lệ, tiếp tục đúng ảnh còn thiếu và để lô tự chạy hết. Không khởi động một lô thứ hai trên cùng thư mục đầu ra.

## Xác định trạng thái thực

1. Xác nhận đúng máy, bản checkout, workflow, nhà cung cấp và thư mục đầu ra. Không suy từ tên sách hoặc máy dùng lần trước.
2. Đọc **log app**, **checkpoint** (nếu có) và **progress.csv** trong đúng thư mục đầu ra. Đối chiếu ảnh nguồn, bước hiện tại (chép, dịch, tạo ảnh) và thời điểm có tiến triển cuối. Bản ghi `done` riêng lẻ không đủ: phải có PNG đúng tên, đọc được và đúng với ảnh nguồn.
3. Nếu khoảng 60 giây không thấy tiến triển, dùng Computer Use xem **cả cửa sổ app và Chrome của đúng lô**. 60 giây là mốc kiểm tra, không phải hạn để hủy: bước tạo ảnh có thể lâu hơn. Nếu Chrome đã đóng, đọc log cuối trước khi mở lại. Nếu không nhìn được màn hình, nói rõ phần chưa xác minh; đừng suy diễn từ checkpoint cũ.

## Giám sát mỗi 5 phút đến hết sách

- Khi được giao theo dõi cả sách, đặt lịch **mỗi 5 phút**, không dừng lịch chỉ vì xong một lô. Mỗi kỳ dùng Computer Use chụp **màn hình app của đúng sách**; lưu mốc giờ, số ảnh trong lô, tổng số ảnh và ảnh/bước đang xử lý nếu thấy được. Khi có bất thường, chụp thêm Chrome đúng phiên nếu còn mở. Ảnh đen/hình nền không thay cho trạng thái app và không tự chứng minh máy khóa.
- Nếu app tự dừng **giữa lô**, kiểm tra app + Chrome + log/checkpoint trước khi thao tác. Tách trường hợp này với khoảng nghỉ giữa hai lô. Nếu xác định lỗi tạm thời đã qua và không còn worker hoặc lô đang đếm ngược, chọn nút app đúng trạng thái. Chỉ **Tiếp tục sau can thiệp** khi thấy đúng lệnh và đúng ảnh trong đúng chat; chỉ **Chạy batch mới** từ ảnh chưa hoàn tất khi không có nguy cơ gửi trùng. Giữ nguyên PNG hợp lệ. Nếu không thể tiếp tục an toàn, ghi lý do và ảnh đang dở; báo một lần khi cần người dùng can thiệp.
- Sau khi phục hồi, kiểm tra app thật sự chạy và xác nhận có PNG hợp lệ khớp `progress.csv`. Nếu người dùng phải bấm Chạy, ghi rõ là chạy thủ công; không tính là auto-next. Theo dõi tiếp cả các ảnh bỏ sót trước điểm bắt đầu gần nhất; chỉ báo xong khi kiểm đủ toàn bộ sách, không dựa vào 10/10 của một lô hoặc checkpoint một mình. Không nhắn mỗi kỳ khi công việc vẫn tiến triển.

## Khi máy khởi động lại hoặc không thấy cửa sổ

Khi mất kết nối rồi truy cập lại mà không thấy cửa sổ, ngay kỳ đó kiểm tra giờ Windows khởi động, tiến trình của đúng app/worker (kể cả chạy ngầm), checkpoint, dòng CSV và PNG mới nhất. Không kết luận chỉ từ cửa sổ hay checkpoint cũ. Nếu Windows vừa khởi động lại, không còn app/worker và các ảnh đã lưu an toàn, mở đúng shortcut Desktop trỏ tới app.pyw, chọn đúng workflow, khôi phục qua nút Chạy. Nếu không xác minh được lệnh của ảnh dở đã gửi hay chưa, để riêng ảnh đó và chỉ chạy ảnh mới chưa gửi; lưu vết ảnh thiếu để xử lý trước khi kết thúc. Không báo khôi phục thành công cho tới khi thấy PNG mới hợp lệ khớp dòng done trong CSV.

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
