# Đặc tả tính năng Buổi 7: Mở rộng bộ lọc `GET /sections`

## 1. Bối cảnh và mục tiêu
Giao diện CourseHub cần chức năng **"Chỉ hiện lớp còn chỗ"** thực thi qua API Backend thay vì chỉ lọc mảng đã tải về trên trình duyệt React, đồng thời giữ nguyên tương thích với các endpoint, schema CSDL, dữ liệu demo và nghiệp vụ đăng ký/hủy (`POST /enrollments`, `DELETE /enrollments/{student_id}/{class_section_id}`) đã có từ Buổi 4–6.

## 2. Yêu cầu nghiệp vụ & API Contract (`GET /sections`)
Endpoint `GET /sections` bổ sung 2 query parameter tùy chọn (`available_only`, `course_code`). Khi không truyền tham số, API phải giữ nguyên hành vi, cấu trúc trường (`class_id`, `course_code`, `capacity`, `enrolled`, `remaining`) và thứ tự hiển thị như trước khi sửa.

| Request | Kết quả mong đợi |
| :-- | :-- |
| `GET /sections` | Danh sách và thứ tự như trước khi sửa; trả HTTP `200`. |
| `GET /sections?available_only=true` | Chỉ trả các dòng có `remaining > 0`; HTTP `200`, có thể trả `[]`. |
| `GET /sections?course_code=INT2204` | Chỉ trả lớp thuộc học phần `INT2204`; chấp nhận chữ thường và khoảng trắng hai đầu. |
| `GET /sections?course_code=INT2204&available_only=true` | Thỏa đồng thời cả hai điều kiện lọc; giữ nguyên tên trường trả về. |
| `GET /sections?course_code=INT9999` | Không có lớp phù hợp: trả HTTP `200` và `[]`, không tự đổi thành `404`. |

## 3. Acceptance Criteria (AC1 – AC6)
- **AC1 – Không tham số**: Kết quả cũ và thứ tự hiển thị (`ORDER BY class_id`) phải được giữ nguyên.
- **AC2 – `available_only=true`**: Kết quả không còn lớp nào có `remaining = 0` hoặc `remaining < 0`.
- **AC3 – `course_code`**: Lọc chính xác theo mã học phần, không phân biệt chữ hoa/thường, tự động loại khoảng trắng ở đầu/cuối chuỗi.
- **AC4 – Kết quả rỗng**: Trả về mảng rỗng `[]` kèm HTTP `200`; không biến thành lỗi `404` (như không tìm thấy sinh viên).
- **AC5 – Bảo toàn hệ thống cũ**: Không thay đổi bảng, view (`v_section_summary`), dữ liệu demo, `POST /enrollments`, `DELETE /enrollments/{student_id}/{class_section_id}`, transaction, `FOR UPDATE` hay HTTP `409`.
- **AC6 – Tích hợp Frontend React**: Khi người dùng bấm checkbox "Chỉ hiện lớp còn chỗ" ở `frontend/src/App.jsx`, trình duyệt gửi request `GET` có query parameter (`available_only=true`) và nhận dữ liệu mới từ server; không chỉ lọc state tại client.

## 4. Ví dụ Input → Expected Output (cho Unit Test độc lập)
Dữ liệu mẫu đầu vào (không phải SQL seed):
```text
INPUT:
  WEB-01 (course_code="INT2204", remaining=0)
  WEB-02 (course_code="INT2204", remaining=2)
  DM-01  (course_code="INT2205", remaining=1)
```

Các trường hợp kiểm thử tối thiểu:
1. Không có tham số (`available_only=False`, `course_code=None`) → `["WEB-01", "WEB-02", "DM-01"]`
2. `available_only=True` → `["WEB-02", "DM-01"]`
3. `course_code=" int2204 "` → `["WEB-01", "WEB-02"]`
4. Kết hợp `course_code="INT2204"` và `available_only=True` → `["WEB-02"]`
5. Mã học phần không tồn tại `course_code="INT9999"` → `[]`

## 5. Giới hạn & Ghi chú nền tảng CSDL
- Hàm `filter_sections` trong `backend/app/section_filters.py` lọc thuần Python trên danh sách mapping nhằm luyện đặc tả và unit test độc lập database.
- Cách lọc ở tầng Python vẫn đọc toàn bộ dòng nếu truy vấn SQL không có điều kiện lọc; với bảng lớn trong thực tế cần đẩy điều kiện `WHERE` và phân trang (`LIMIT`/`OFFSET` hoặc keyset) xuống SQL với **parameterized query** (bind parameters), tuyệt đối không nối chuỗi f-string vào SQL.
- Trong repository hiện tại (kế thừa Buổi 5–6), `GET /sections` đã có sẵn truy vấn parameterized SQL `WHERE` hỗ trợ `available_only`, `course_code`, `q`, `skip`, `limit`. Buổi 7 bổ sung `section_filters.filter_sections` làm lớp lọc chuẩn có unit test độc lập và kết hợp kiểm soát tính nhất quán ở Backend.
