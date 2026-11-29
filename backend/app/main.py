from __future__ import annotations

import logging
from multiprocessing import connection

from fastapi import FastAPI, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from .database import engine
from .demo_guard import demo_read_only_guard
from .schemas import EnrollmentCreate
from .section_filters import filter_sections

logger = logging.getLogger(__name__)

app = FastAPI(
    title="CourseHub API",
    version="0.4.0",
    description="API thuc hanh Buoi 4 - transaction, locking va hieu nang",
)
app.middleware("http")(demo_read_only_guard)
# Buoi 5: chi cho phep frontend local goi API qua trinh duyet.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "PATCH"],
    allow_headers=["Content-Type"],
)   

@app.get("/")
def read_root() -> dict[str, str]:
    return {"message": "CourseHub API dang hoat dong"}

@app.get("/health")
def health_check() -> dict[str, str]:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        logger.exception("Khong ket noi duoc co so du lieu")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Khong ket noi duoc co so du lieu",
        ) from exc
    return {"status": "ok", "database": "connected"}

'''
@app.get("/courses")
def list_courses(
    q: str | None = Query(default=None, min_length=1),
) -> list[dict[str, object]]:
    sql = """
        SELECT code, name, credits
        FROM courses
    """
    parameters: dict[str, object] = {}

    if q is not None:
        keyword = q.strip().lower()
        if not keyword:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tu khoa tim kiem khong duoc rong",
            )
    
        sql += """
            WHERE LOWER(code) LIKE :keyword
                OR LOWER(name) LIKE :keyword
        """
        parameters["keyword"] = f"%{keyword}%"

    sql += " ORDER BY code"

    with engine.connect() as connection:
        rows = connection.execute(text(sql), parameters).mappings().all()

    return [dict(row) for row in rows]
'''
#Bài 4. Tìm kiếm và phân trang
@app.get("/courses")
def list_courses(
    q: str | None = Query(default=None, min_length=1),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=10, ge=1, le=100),
) -> list[dict[str, object]]:
    sql = """
        SELECT code, name, credits
        FROM courses
    """
    
    parameters: dict[str, object] = {
        "skip": skip,
        "limit": limit
    }

    if q is not None:
        keyword = q.strip().lower()
        if not keyword:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tu khoa tim kiem khong duoc rong",
            )
    
        sql += """
            WHERE LOWER(code) LIKE :keyword
                OR LOWER(name) LIKE :keyword
        """
        parameters["keyword"] = f"%{keyword}%"

    sql += " ORDER BY code LIMIT :limit OFFSET :skip"

    with engine.connect() as connection:
        rows = connection.execute(text(sql), parameters).mappings().all()

    return [dict(row) for row in rows]

@app.get("/courses/{course_code}")
def get_course(course_code: str) -> dict[str, object]:
    sql = """
        SELECT code, name, credits
        FROM courses
        WHERE code = :course_code 
    """

    with engine.connect() as connection:
        row = connection.execute(
            text(sql),
            {"course_code": course_code.upper()},
        ).mappings().first()

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Khong tim thay hoc phan",
        )

    return dict(row)

@app.get("/sections")
def list_sections(
    available_only: bool = False,
    q: str | None = Query(default=None),
    course_code: str | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int | None = Query(default=None, ge=1, le=100),
) -> list[dict[str, object]]:
    sql = """
        SELECT class_id, course_code, capacity, enrolled, remaining
        FROM v_section_summary
    """
    conditions: list[str] = []
    skip_val = skip if isinstance(skip, int) else 0
    parameters: dict[str, object] = {
        "skip": skip_val,
    }

    if available_only is True:
        conditions.append("remaining > 0")

    if isinstance(course_code, str):
        code_val = course_code.strip().upper()
        if code_val:
            conditions.append("course_code = :course_code")
            parameters["course_code"] = code_val

    if isinstance(q, str):
        keyword = q.strip().lower()
        if keyword:
            conditions.append("(LOWER(class_id) LIKE :keyword OR LOWER(course_code) LIKE :keyword)")
            parameters["keyword"] = f"%{keyword}%"

    if conditions:
        sql += " WHERE " + " AND ".join(conditions)

    sql += " ORDER BY class_id"

    if isinstance(limit, int):
        parameters["limit"] = limit
        sql += " LIMIT :limit OFFSET :skip"
    elif skip_val > 0:
        sql += " OFFSET :skip"

    with engine.connect() as connection:
        rows = connection.execute(text(sql), parameters).mappings().all()

    return filter_sections(
        [dict(row) for row in rows],
        course_code=course_code,
        available_only=available_only,
    )

@app.get("/students/{student_id}/enrollments")
def list_student_enrollments(student_id: str) -> list[dict[str, object]]:
    student_sql = "SELECT id FROM students WHERE id = :student_id"
    enrollment_sql = """
        SELECT e.student_id,
            s.name AS student_name,
            cs.id AS class_section_id,
            c.code AS course_code,
            c.name AS course_name,
            e.registered_at
        FROM enrollments AS e
        JOIN students AS s ON s.id = e.student_id
        JOIN class_sections AS cs ON cs.id = e.class_section_id
        JOIN courses AS c ON c.code = cs.course_code
        WHERE e.student_id = :student_id
        ORDER BY cs.id
    """
    with engine.connect() as connection: 
        student = connection.execute(
            text(student_sql),
            {"student_id": student_id},
        ).first()

        if student is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Khong tim thay sinh vien",
            )
        
        rows = connection.execute(
            text(enrollment_sql),
            {"student_id": student_id},
        ).mappings().all()

    return [dict(row) for row in rows]  

@app.post(
    "/enrollments",
    status_code=status.HTTP_201_CREATED,
)
def create_enrollment(payload: EnrollmentCreate) -> dict[str, str]:
    student_sql = "SELECT id FROM students WHERE id = :student_id"
    lock_section_sql = """
        SELECT id, capacity
        FROM class_sections
        WHERE id = :class_section_id
        FOR UPDATE
    """
    
    duplicate_sql = """
        SELECT 1
        FROM enrollments
        WHERE student_id = :student_id
            AND class_section_id = :class_section_id
    """
    count_sql = """
        SELECT COUNT(*)
        FROM enrollments
        WHERE class_section_id = :class_section_id
    """
    insert_sql = """
        INSERT INTO enrollments (student_id, class_section_id)
        VALUES (:student_id, :class_section_id)
    """
    event_sql = """
        INSERT INTO enrollment_events
            (student_id, class_section_id, event_type, source, dataset)
        VALUES
            (:student_id, :class_section_id, 'CREATED', 'api', 'demo')
    """
    parameters = {
        "student_id": payload.student_id,
        "class_section_id": payload.class_section_id,
    }

    try:
        with engine.begin() as connection:
            student = connection.execute(
                text(student_sql),
                {"student_id": payload.student_id},
            ).first()
            if student is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Khong tim thay sinh vien",
                )
            
            section = connection.execute(
                text(lock_section_sql),
                {"class_section_id": payload.class_section_id},
            ).mappings().first()
            if section is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Khong tim thay lop hoc phan",
                )
            duplicated = connection.execute(
                text(duplicate_sql), parameters
            ).first()
            if duplicated is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Sinh vien da dang ky lop nay",
                )
            enrolled = connection.execute(
                text(count_sql),
                {"class_section_id": payload.class_section_id},
            ).scalar_one()
            if int(enrolled) >= int(section["capacity"]):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Lop hoc phan da het cho",
                )
            
            connection.execute(text(insert_sql), parameters)
            connection.execute(text(event_sql), parameters)
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Dang ky xung dot voi du lieu hien tai",
    ) from exc

    return {
        "message": "Dang ky thanh cong",
        "student_id": payload.student_id,
        "class_section_id": payload.class_section_id,
    }

@app.delete(
    "/enrollments/{student_id}/{class_section_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_enrollment(student_id: str, class_section_id: str) -> Response:
    lock_section_sql = """
        SELECT id
        FROM class_sections
        WHERE id = :class_section_id
        FOR UPDATE
    """
    delete_sql = """
        DELETE FROM enrollments
        WHERE student_id = :student_id
          AND class_section_id = :class_section_id
        RETURNING student_id
    """
    event_sql = """
        INSERT INTO enrollment_events
            (student_id, class_section_id, event_type, source, dataset)
        VALUES
            (:student_id, :class_section_id, 'CANCELLED', 'api', 'demo')
    """
    parameters = {
        "student_id": student_id,
        "class_section_id": class_section_id,
    }

    with engine.begin() as connection:
        section = connection.execute(
            text(lock_section_sql),
            {"class_section_id": class_section_id},
        ).first()
        if section is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Khong tim thay lop hoc phan",
            )

        deleted = connection.execute(
            text(delete_sql), parameters
        ).first()
        if deleted is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Khong tim thay dang ky can huy",
            )

        connection.execute(text(event_sql), parameters)

    return Response(status_code=status.HTTP_204_NO_CONTENT)




#Bài 1. API danh sách giảng viên
@app.get("/lecturers")
def list_lecturers() -> list[dict[str, object]]:
    sql = """
        SELECT id, name
        FROM lecturers
        ORDER BY id
    """
    with engine.connect() as connection:
        rows = connection.execute(text(sql)).mappings().all()

    return [dict(row) for row in rows]


#Bài 2. API chi tiết một lớp học phần
@app.get("/sections/{section_id}")
def get_section_detail(section_id: str) -> dict[str, object]:
    sql = """
        SELECT 
            cs.id AS class_id,
            cs.course_code,
            c.name AS course_name,
            sem.name AS semester_name,
            cs.lecturer_id,
            l.name AS lecturer_name,
            cs.capacity,
            v.enrolled,
            v.remaining
        FROM class_sections AS cs
        JOIN courses AS c ON cs.course_code = c.code
        JOIN semesters AS sem ON cs.semester_code = sem.code
        JOIN lecturers AS l ON cs.lecturer_id = l.id
        JOIN v_section_summary AS v ON cs.id = v.class_id
        WHERE cs.id = :section_id
    """
    
    with engine.connect() as connection:
        row = connection.execute(
            text(sql),
            {"section_id": section_id.upper()}
        ).mappings().first()
        
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Khong tim thay lop hoc phan"
        )
        
    return dict(row)


#Bài 3. Cập nhật sức chứa bằng PATCH
from .schemas import SectionCapacityUpdate

@app.patch("/sections/{section_id}/capacity")
def update_section_capacity(section_id: str, payload: SectionCapacityUpdate) -> dict[str, object]:
    check_sql = """
        SELECT class_id, capacity, enrolled 
        FROM v_section_summary 
        WHERE class_id = :section_id
    """
    
    update_sql = """
        UPDATE class_sections 
        SET capacity = :capacity 
        WHERE id = :section_id
    """
    
    with engine.begin() as connection:
        section = connection.execute(
            text(check_sql), 
            {"section_id": section_id.upper()}
        ).mappings().first()
        
        if section is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Khong tim thay lop hoc phan",
            )
            
        if payload.capacity < section["enrolled"]:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Sức chứa mới ({payload.capacity}) không được nhỏ hơn số sinh viên đã đăng ký ({section['enrolled']})",
            )
            
        connection.execute(
            text(update_sql),
            {
                "capacity": payload.capacity,
                "section_id": section_id.upper()
            }
        )
        
    return {
        "message": "Cập nhật sức chứa thành công",
        "section_id": section_id.upper(),
        "capacity": payload.capacity,
        "remaining": payload.capacity - section["enrolled"]
    }


#Bài 4. Tìm kiếm và phân trang
#Phần code đã viết ở bên trên 

#Bài 5. Hoàn thiện Collection Postman


# ==========================================
# BUỔI 4 - ASSIGNMENT
# ==========================================

# Bài 1. API đọc lịch sử đăng ký
@app.get("/enrollment-events")
def list_enrollment_events(
    student_id: str | None = Query(default=None),
    event_type: str | None = Query(default=None),
    dataset: str | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
) -> list[dict[str, object]]:
    sql = """
        SELECT *
        FROM enrollment_events
    """
    conditions: list[str] = []
    skip_val = skip if isinstance(skip, int) else 0
    limit_val = limit if isinstance(limit, int) else 50
    parameters: dict[str, object] = {
        "skip": skip_val,
        "limit": limit_val,
    }

    if isinstance(student_id, str):
        student_id_val = student_id.strip()
        if student_id_val:
            conditions.append("student_id = :student_id")
            parameters["student_id"] = student_id_val

    if isinstance(event_type, str):
        event_type_val = event_type.strip().upper()
        if event_type_val:
            conditions.append("event_type = :event_type")
            parameters["event_type"] = event_type_val

    if isinstance(dataset, str):
        dataset_val = dataset.strip()
        if dataset_val:
            conditions.append("dataset = :dataset")
            parameters["dataset"] = dataset_val

    if conditions:
        sql += " WHERE " + " AND ".join(conditions)

    sql += " ORDER BY occurred_at DESC, id DESC LIMIT :limit OFFSET :skip"

    with engine.connect() as connection:
        rows = connection.execute(text(sql), parameters).mappings().all()

    return [dict(row) for row in rows]


# Bài 2. Kiểm thử rollback nhiều bảng (Endpoint demo thử nghiệm)
@app.post(
    "/demo/rollback-test",
    status_code=status.HTTP_201_CREATED,
    tags=["demo"],
)
def demo_rollback_test(
    payload: EnrollmentCreate,
    fail_event_type: bool = Query(
        default=True,
        description="Nếu True, cố ý gán event_type không hợp lệ ('INVALID_EVENT') để gây lỗi CHECK constraint và kích hoạt rollback",
    ),
) -> dict[str, str]:
    student_sql = "SELECT id FROM students WHERE id = :student_id"
    lock_section_sql = """
        SELECT id, capacity
        FROM class_sections
        WHERE id = :class_section_id
        FOR UPDATE
    """
    duplicate_sql = """
        SELECT 1
        FROM enrollments
        WHERE student_id = :student_id
            AND class_section_id = :class_section_id
    """
    count_sql = """
        SELECT COUNT(*)
        FROM enrollments
        WHERE class_section_id = :class_section_id
    """
    insert_sql = """
        INSERT INTO enrollments (student_id, class_section_id)
        VALUES (:student_id, :class_section_id)
    """
    event_sql = """
        INSERT INTO enrollment_events
            (student_id, class_section_id, event_type, source, dataset)
        VALUES
            (:student_id, :class_section_id, :event_type, 'demo_api', 'demo')
    """
    parameters = {
        "student_id": payload.student_id,
        "class_section_id": payload.class_section_id,
        "event_type": "INVALID_EVENT" if fail_event_type else "CREATED",
    }

    try:
        with engine.begin() as connection:
            student = connection.execute(
                text(student_sql),
                {"student_id": payload.student_id},
            ).first()
            if student is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Khong tim thay sinh vien",
                )

            section = connection.execute(
                text(lock_section_sql),
                {"class_section_id": payload.class_section_id},
            ).mappings().first()
            if section is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Khong tim thay lop hoc phan",
                )

            duplicated = connection.execute(
                text(duplicate_sql),
                {
                    "student_id": payload.student_id,
                    "class_section_id": payload.class_section_id,
                },
            ).first()
            if duplicated is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Sinh vien da dang ky lop nay",
                )

            enrolled = connection.execute(
                text(count_sql),
                {"class_section_id": payload.class_section_id},
            ).scalar_one()
            if int(enrolled) >= int(section["capacity"]):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Lop hoc phan da het cho",
                )

            # 1. Thao tác INSERT enrollments thành công trước
            connection.execute(
                text(insert_sql),
                {
                    "student_id": payload.student_id,
                    "class_section_id": payload.class_section_id,
                },
            )

            # 2. Thao tác INSERT enrollment_events cố ý thất bại nếu fail_event_type = True
            # (Vi phạm ck_enrollment_events_type CHECK (event_type IN ('CREATED', 'CANCELLED')))
            connection.execute(text(event_sql), parameters)

    except IntegrityError as exc:
        # Khi INSERT enrollment_events thất bại, khối engine.begin() tự động rollback toàn bộ transaction
        # dẫn đến thao tác INSERT enrollments trước đó bị hủy bỏ, số lượng enrollments không thay đổi!
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Transaction rollback thành công: Lỗi ràng buộc khi ghi enrollment_events (enrollments không bị tăng).",
        ) from exc

    return {
        "message": "Dang ky demo thanh cong",
        "student_id": payload.student_id,
        "class_section_id": payload.class_section_id,
    }
