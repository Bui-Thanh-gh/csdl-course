# CourseHub Week 07 - Release Candidate

## Spec / Implementation
- **Branch / Base commit**: `week07-release-candidate` (tạo từ commit Buổi 6 `6f39f11 ci: add Flake8 lint step to backend workflow for static code check`)
- **PR / Reviewer**: Chuẩn bị tạo PR từ `week07-release-candidate` vào `main` (chưa commit/push từ xa để reviewer kiểm tra diff trước).
- **Feature, AC1..AC6**:
  - **AC1 (Không tham số)**: PASS — `GET /sections` (trực tiếp `uvicorn` `127.0.0.1:8001` và qua Nginx `127.0.0.1:8080/api/sections`) trả HTTP `200`, 5 lớp theo thứ tự `ORDER BY class_id`: `['DM-01', 'PY-01', 'RACE-01', 'WEB-01', 'WEB-02']`.
  - **AC2 (`available_only=true`)**: PASS — trả HTTP `200`, 4 lớp `['PY-01', 'RACE-01', 'WEB-01', 'WEB-02']` (loại `DM-01` có `remaining=0`).
  - **AC3 (`course_code` không phân biệt hoa/thường, trim khoảng trắng)**: PASS — `course_code=INT2204`, `course_code=%20int2204%20` và `course_code=INT2204&available_only=true` đều trả HTTP `200`, 3 lớp `['RACE-01', 'WEB-01', 'WEB-02']`.
  - **AC4 (Kết quả rỗng `[]` + `200`)**: PASS — `GET /sections?course_code=INT9999` trả HTTP `200` và `[]`.
  - **AC5 (Bảo toàn schema/POST/DELETE/409)**: PASS — giữ nguyên bảng, view `v_section_summary`, dữ liệu demo, transaction và `FOR UPDATE` trong `POST /enrollments` và `DELETE /enrollments/{student_id}/{class_section_id}`.
  - **AC6 (Checkbox React gọi API)**: PASS về mã nguồn & build (`frontend/src/App.jsx`: `loadData()` tạo `sectionsPath`, dependency `[studentId, refresh, onlyAvailable]`, bỏ lọc local `!onlyAvailable || row.remaining > 0`). Lưu ý: kiểm tra live trên Chrome qua `chrome_devtools` MCP chưa chạy được do Chrome chưa bật remote debugging (`DevToolsActivePort` ENOENT).
- **Diff quan trọng và cách tự kiểm chứng**:
  - `backend/app/section_filters.py`: hàm thuần Python `filter_sections(rows, *, course_code=None, available_only=False)`.
  - `backend/tests/test_section_filters.py`: 6 unit test độc lập database/HTTP.
  - `backend/app/demo_guard.py`: middleware tùy chọn `demo_read_only_guard` trả `403` cho các method ghi khi `DEMO_READ_ONLY=1` (mặc định `0`).
  - `backend/app/main.py`: gắn `demo_read_only_guard` sau `app = FastAPI(...)` và áp dụng `filter_sections` ở phần `return` của `GET /sections` (bảo toàn SQL parameterized `WHERE`, `q`, `skip`, `limit` từ Buổi 5).
  - `frontend/src/App.jsx`: nối checkbox `onlyAvailable` sang query parameter `available_only=true` của `/sections`.
  - `scripts/smoke_release.py`: smoke test read-only qua Nginx `127.0.0.1:8080`.
  - `docs/feature_spec_week07.md`: đặc tả contract, AC1–AC6 và ví dụ input/expected output.

## Testing
- `.\.venv\Scripts\python.exe -m pytest backend/tests -q`: **8 passed in 1.48s** (`2` từ `test_openapi_contract.py` + `6` từ `test_section_filters.py`).
- `.\.venv\Scripts\python.exe -m flake8 backend/app backend/tests --count --select=E9,F63,F7,F82 --show-source --statistics`: **0** lỗi.
- `.\.venv\Scripts\python.exe -m compileall -q backend`: Thành công (exit code 0).
- `npm test` (trong `frontend/`): **8 passed, 0 failed** (`tests/api.test.mjs`).
- `npm run build` (trong `frontend/`): Thành công (`dist/` built in 894ms).
- **Kiểm thử trực tiếp qua Uvicorn (`127.0.0.1:8001` với `DEMO_READ_ONLY=0` và `127.0.0.1:8002` với `DEMO_READ_ONLY=1`)**:
  - `GET /health`: `200 {'status': 'ok', 'database': 'connected'}`
  - `GET /openapi.json` (`/sections`): tham số `['available_only', 'q', 'course_code', 'skip', 'limit']`
  - `GET /sections` + biến thể filter (`available_only=true`, `course_code=INT2204`, `%20int2204%20`, kết hợp, `INT9999`): tất cả `200` đúng contract.
  - `404`: `GET /students/99999999/enrollments` và `POST /enrollments` (`99999999`) → `404 {'detail': 'Khong tim thay sinh vien'}`.
  - `POST /enrollments` (`22000004`, `PY-01`): `201`; SQL xác nhận `v_section_summary` (`enrolled: 2, remaining: 0`), `enrollments` có bản ghi, `enrollment_events` (`CREATED`).
  - `DELETE /enrollments/22000004/PY-01`: `204 ''`; SQL xác nhận `v_section_summary` (`enrolled: 1, remaining: 1`), `enrollments` rỗng, `enrollment_events` (`CANCELLED`).
  - Concurrency (`RACE-01` capacity=1 với `22000002` và `22000004`): `22000004` → `201 Created`, `22000002` → `409 Conflict {'detail': 'Lop hoc phan da het cho'}` (đã hủy dọn sạch `RACE-01` sau kiểm thử).
  - Rollback (`POST /demo/rollback-test?fail_event_type=true`): `409 Conflict`, số lớp của `22000003` trước/sau giữ nguyên (`2`).
  - `DEMO_READ_ONLY=1` (`127.0.0.1:8002`): `GET /sections?available_only=true` → `200`, `POST /enrollments` → `403 Forbidden`, `DELETE` → `403 Forbidden`.
- **Docker Compose & Smoke (`scripts/smoke_release.py`)**:
  - `docker compose up --build -d`: `csdl-course-backend-1` (`healthy`, `8000->8000`) và `csdl-course-frontend-1` (`Up`, `8080->80`).
  - `PASS GET /api/health (HTTP 200 + JSON object)`
  - `PASS GET /api/sections?available_only=true (4 lớp)`

## AI / Security
- **Đề xuất AI đã sử dụng và xác minh**:
  - Tạo `backend/app/section_filters.py` + 6 unit test `backend/tests/test_section_filters.py` (xác minh bằng `pytest`).
  - Ghép `filter_sections` vào `GET /sections` mà vẫn giữ nguyên SQL parameterized `WHERE`/`q`/`skip`/`limit` từ Buổi 5.
  - Sửa `frontend/src/App.jsx` để truyền `available_only=true` lên API và bỏ lọc local `onlyAvailable` (xác minh bằng `npm test`, `npm run build`, Compose).
- **Đề xuất/bẫy đã tránh**:
  - Không thay toàn bộ `backend/app/main.py`; không đổi `/sections` thành `/api/sections` ở FastAPI; không đụng `POST/DELETE` hay `FOR UPDATE`; không đưa `.env` hoặc mật khẩu vào prompt/git.
- **Security Gate (Demo)**:
  - Chưa có authentication/authorization thực sự; ô nhập mã sinh viên chỉ chọn bộ dữ liệu demo.
  - Đã bổ sung và kiểm chứng `backend/app/demo_guard.py` (`DEMO_READ_ONLY=1` trả `403` cho `POST`/`DELETE`, mặc định `0` cho môi trường học local).

## Bài tập tự luyện (Mục XV.2)
- **Bài 1 (Bắt buộc)**: Bộ lọc `course_code` đã được hỗ trợ ở API và kiểm thử bằng `test_section_filters.py` (`INT2204`, `" int2204 "`, `INT9999` → `[]`, kết hợp `available_only=True`) và qua HTTP `uvicorn`/`Nginx`.
- **Bài 2 (Bắt buộc)**: Thử đổi `remaining > 0` thành `remaining >= 0` trong `section_filters.py`: dự đoán 2 test `test_available_only_excludes_full_sections` và `test_combined_filters` sẽ FAIL do giữ nhầm `WEB-01` (`remaining=0`). Kết quả thực tế: `2 failed, 4 passed in 0.20s` đúng như dự đoán; đã khôi phục `> 0` và chạy lại toàn bộ `8 passed`.
- **Bài 3 (Bắt buộc – Luồng HTTP → Log → SQL → UI tái hiện được)**:
  1. Gửi `GET http://127.0.0.1:8080/api/sections?available_only=true` (hoặc `GET http://127.0.0.1:8001/sections?available_only=true` trực tiếp tới `uvicorn`).
  2. Nginx (`csdl-course-frontend-1`) proxy `/api/sections?available_only=true` → `http://backend:8000/sections?available_only=true`.
  3. Uvicorn log ghi nhận `200 OK` (ví dụ `INFO: 127.0.0.1:51242 - "GET /sections?available_only=true HTTP/1.1" 200 OK`).
  4. FastAPI `list_sections` truy vấn `v_section_summary` (`WHERE remaining > 0 ORDER BY class_id`) và chạy `filter_sections(..., available_only=True)`, trả 4 lớp (`PY-01`, `RACE-01`, `WEB-01`, `WEB-02`), loại `DM-01` (`remaining=0`).
  5. React `App.jsx` khi tick checkbox "Chỉ hiện lớp còn chỗ" kích hoạt `useEffect` gọi `/sections?available_only=true` và render bảng theo dữ liệu server.
- **Bài 4 (Mở rộng CSDL)**:
  - `backend/app/main.py` dùng SQL parameterized `WHERE` (`remaining > 0`, `course_code = :course_code`, `LOWER(...) LIKE :keyword`, `LIMIT :limit OFFSET :skip`).
  - Kết quả `EXPLAIN (ANALYZE, BUFFERS)` cho truy vấn `v_section_summary` với `WHERE remaining > 0 AND course_code = :course_code ORDER BY class_id LIMIT :limit OFFSET :skip` (`INT2204`): `Limit` → `GroupAggregate` (`Filter: ((cs.capacity - count(e.student_id)) > 0)`) → `Hash Right Join` → `Seq Scan on class_sections cs` (`Filter: ((course_code)::text = 'INT2204'::text)`), `Execution Time: 0.251 ms`.
  - Cần `WHERE` ở CSDL để giảm số dòng đọc/truyền về tầng Python và tận dụng index; `LIMIT`/`OFFSET` phù hợp dữ liệu nhỏ hoặc nhảy trang tùy ý, còn với dữ liệu lớn/phân trang sâu cần chuyển sang **keyset pagination** (`WHERE class_id > :last_id ORDER BY class_id LIMIT :limit`) để tránh chi phí quét bỏ `OFFSET` dòng.

## Release / Demo & PR Checklist
- **URL local**: `http://127.0.0.1:8080` (UI qua Nginx), `http://127.0.0.1:8080/api/sections` (API qua Nginx), `http://127.0.0.1:8001/docs` (khi chạy `uvicorn` local tránh cổng 8000 đang xung đột trên host).
- **Public URL**: Không triển khai public.
- **Known issues / Giới hạn**:
  1. Trên host Windows, một dịch vụ khác (`Personal Finance API`, PID `25836` trên `[::1]:8000`) đang xung đột cổng `8000` với `127.0.0.1:8000`, nên kiểm thử `uvicorn` local dùng `--port 8001` (và Compose dùng cổng `8080/api`).
  2. Kiểm thử tự động trình duyệt via `chrome_devtools` MCP chưa thực hiện được do Chrome chưa bật remote debugging (`DevToolsActivePort` ENOENT); người dùng có thể tự mở `http://127.0.0.1:8080` và xem tab Network.
  3. GitHub Actions CI chạy unit/OpenAPI contract test, `flake8`, `npm test`, `npm run build` và `docker compose build`; không kết nối DB host trên runner.
- **Mẫu Release Notes (`v0.7.0-rc1`)**:
  - **New**: Optional `available_only` & `course_code` filtering on `GET /sections` via `filter_sections`; React checkbox queries API; optional `DEMO_READ_ONLY` guard (`demo_guard.py`); read-only smoke script (`scripts/smoke_release.py`).
  - **Verified**: `pytest` 8 passed, `flake8` 0 errors, `npm test` 8 passed, Vite build OK, `uvicorn` HTTP/SQL/201/204/404/409/403 PASS, Docker Compose + `smoke_release.py` PASS.
  - **Limitations**: Host PostgreSQL local-only; no authentication/authorization; host port 8000 collision note.
