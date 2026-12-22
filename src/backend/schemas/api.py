"""Модели публичного API; общие поля переиспользуются из schemas.data."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import (
    AliasChoices,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StrictInt,
    field_validator,
    model_validator,
)

from backend.schemas.data import (
    AssignmentResponse,
    AssignmentTargetResponse,
    DisciplineBase,
    DisciplineResponse,
    MemberRole,
    MemberStatus,
    ModuleResponse,
    SubmissionReviewRequest,
    SubmissionStatus,
    UserProfileResponse,
    UserPublicBase,
    UserResponse,
)
from backend.services.file_validation import MAX_FILE_SIZE_BYTES

StudentSubmissionStatus = Literal[
    "not_submitted", "draft", "submitted", "in_review", "graded", "returned"
]


class ErrorResponse(BaseModel):
    detail: str


class HealthResponse(BaseModel):
    status: Literal["ok"]


class AlreadyMemberErrorResponse(ErrorResponse):
    discipline_id: UUID | None = None


class AuthRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [{"email": "student@mail.ru", "password": "ExamplePass123"}]
        },
    )

    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=1, max_length=64)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.lower()


class DemoStartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["teacher", "student"]


class AuthResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user_id: UUID
    session_id: UUID
    expires_in: int = 900


RegisterResponse = UserPublicBase
UserInfoResponse = UserProfileResponse


class CourseItem(DisciplineResponse):
    role: MemberRole | None = Field(
        default=None, validation_alias=AliasChoices("role", "member_role")
    )
    team_id: UUID | None = None
    author_first_name: str
    author_last_name: str


class CourseDataResponse(DisciplineResponse):
    role: MemberRole | None = None
    invite_code: str | None = None
    author_first_name: str
    author_last_name: str


class CourseCreateRequest(DisciplineBase):
    model_config = ConfigDict(extra="forbid")
    status: Literal["draft", "published"]
    author_id: UUID
    module_id: UUID | None = None
    cover_file_id: UUID | None = None


class CourseCreatedResponse(DisciplineResponse):
    invite_code: str = Field(
        description="Код приглашения курса, генерируемый сервером (8 символов [A-HJ-KM-NP-Z2-9])"
    )


class ModuleDataResponse(ModuleResponse):
    disciplines: list[DisciplineResponse]


class CourseMemberResponse(UserResponse):
    user_id: UUID
    member_id: UUID
    discipline_id: UUID
    role: MemberRole
    status: MemberStatus
    team_id: UUID | None = None
    middle_name: str | None = None
    avatar_id: UUID | None = None
    enrolled_at: datetime


class AssignmentTargetProfileResponse(AssignmentTargetResponse):
    user_id: UUID
    first_name: str
    last_name: str
    email: str


class AssignmentDataResponse(BaseModel):
    assignment: AssignmentResponse
    targets: list[AssignmentTargetProfileResponse]
    discipline_title: str | None = None
    role: MemberRole | None = None


class AssignmentCommentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    body: str = Field(min_length=1, max_length=4000)
    request_id: UUID


class AssignmentComment(BaseModel):
    id: int
    author_id: UUID
    first_name: str
    last_name: str
    body: str
    created_at: datetime


class CourseAssignmentItem(AssignmentResponse):
    """Элемент списка заданий курса; для студента содержит статус его сдачи и оценку."""

    submission_id: UUID | None = None
    submission_status: StudentSubmissionStatus | None = None
    score: int | float | None = None
    student_count: int | None = None
    submitted_count: int | None = None
    ungraded_count: int | None = None


class DeadlineItem(BaseModel):
    """Элемент общего списка ближайших дедлайнов пользователя по всем курсам."""

    assignment_id: UUID
    title: str
    due_date: datetime
    discipline_id: UUID
    discipline_title: str
    course_role: MemberRole
    submission_status: StudentSubmissionStatus | None = None


class SubmissionFileSummary(BaseModel):
    file_id: UUID
    file_name: str | None = None
    size_bytes: int | None = None
    mime_type: str | None = None
    download_url: str


class AssignmentStudentSubmissionResponse(BaseModel):
    """Статус сдачи студента курса на проверке задания (включая not_submitted)."""

    user_id: UUID
    first_name: str
    last_name: str
    middle_name: str | None = None
    email: str
    status: StudentSubmissionStatus
    submission_id: UUID | None = None
    submitted_at: datetime | None = None
    is_late: bool | None = None
    score: int | float | None = None
    feedback: str | None = None
    graded_at: datetime | None = None
    file: SubmissionFileSummary | None = None


class RecentSubmissionItem(BaseModel):
    """Элемент ленты последних сданных работ по курсам преподавателя."""

    submission_id: UUID
    assignment_id: UUID
    assignment_title: str
    discipline_id: UUID
    discipline_title: str
    student_id: UUID
    student_first_name: str
    student_last_name: str
    submitted_at: datetime
    is_late: bool
    status: Literal["submitted", "graded"]


class GradeResponse(BaseModel):
    assignment_id: UUID
    assignment_title: str
    max_score: int = Field(gt=0)
    due_date: datetime | None
    submission_id: UUID | None
    status: SubmissionStatus | None
    score: float | None = Field(ge=0, allow_inf_nan=False)
    feedback: str | None
    graded_at: datetime | None
    attempt_number: int | None = Field(ge=1)

    @model_validator(mode="after")
    def check_grade(self):
        if self.score is not None and self.score > self.max_score:
            raise ValueError("Оценка превышает максимум задания")
        if self.submission_id is None and any(
            v is not None
            for v in (
                self.status,
                self.score,
                self.feedback,
                self.graded_at,
                self.attempt_number,
            )
        ):
            raise ValueError("Данные сдачи отсутствуют")
        return self


class ProfileSettingsUpdate(BaseModel):
    """Public self-service fields. Internal UserUpdate also supports password hashes."""

    model_config = ConfigDict(extra="forbid")
    middle_name: str | None = Field(default=None, max_length=100)
    avatar_id: UUID | None = None
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)

    @field_validator("first_name", "last_name", mode="before")
    @classmethod
    def clean_name(cls, value):
        if value is None:
            raise ValueError("Имя и фамилия не могут быть пустыми")
        return value.strip() if isinstance(value, str) else value

    @field_validator("middle_name", mode="before")
    @classmethod
    def clean_middle_name(cls, value):
        return value.strip() or None if isinstance(value, str) else value


class DeleteAccountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: str = Field(min_length=1, max_length=64)


class GradeSubmissionRequest(SubmissionReviewRequest):
    """Оценивание; возврат выполняется отдельным /return_submission."""

    model_config = ConfigDict(extra="forbid")
    status: Literal["graded"] = "graded"
    score: StrictInt = Field(ge=0, le=999, description="Итоговый балл (0..999)")
    grader_id: UUID | None = None


class FileUploadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    file_name: str = Field(min_length=1, max_length=255)
    file_type: Literal["document", "video", "image", "archive"]
    mime_type: str = Field(min_length=3, max_length=128, pattern=r"^[\w.+-]+/[\w.+-]+$")
    size_bytes: int = Field(gt=0, le=MAX_FILE_SIZE_BYTES)
    lesson_id: UUID | None = None
    submission_id: UUID | None = None


from backend.schemas.data import (
    FileResponse,
    FileType,
    LessonResponse,
    SubmissionResponse,
)


class MaterialFileSummary(BaseModel):
    id: UUID
    file_type: FileType
    file_name: str | None = None
    mime_type: str | None = None
    size_bytes: int | None = None


class CourseMaterialItem(LessonResponse):
    files: list[MaterialFileSummary] = Field(default_factory=list)


class MaterialDataResponse(BaseModel):
    material: LessonResponse
    files: list[FileResponse]


class MaterialsResponse(BaseModel):
    items: list[CourseMaterialItem]


class SubmissionListItem(SubmissionResponse):
    files: list[FileResponse] = Field(default_factory=list)


class SubmissionsResponse(BaseModel):
    items: list[SubmissionListItem]


class SubmissionDataResponse(BaseModel):
    submission: SubmissionResponse
    files: list[FileResponse]


class FileUploadResponse(BaseModel):
    file_id: UUID
    upload_url: str
    fields: dict[str, str]
    expires_in: int


class FileDownloadResponse(BaseModel):
    download_url: str
    expires_in: int | None
