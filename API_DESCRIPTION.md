# API Pocket LMS

Точные схемы и примеры — [API_CONTRACT_REVIEW.md](API_CONTRACT_REVIEW.md), OpenAPI — [openapi.json](openapi.json). Решения аналитиков — [docs/API_REVIEW_2026-11-04.md](docs/API_REVIEW_2026-11-04.md).

Все методы API находятся под префиксом `/api`. `GET /api/get_courses`, `/api/get_modules`, `/api/get_assignments`, `/api/get_groups`, `/api/get_members`, `/api/get_team_members` и `/api/get_grades` возвращают массивы. Материалы и сдачи сохраняют `MaterialsResponse`/`SubmissionsResponse` с `items`.

Публичное обновление профиля: `first_name`, `last_name`, `middle_name`, `avatar_id`. Email/SMTP отложены. Самостоятельное удаление — `DELETE /api/delete_account` с `current_password`. При регистрации действует список российских почтовых сервисов.

GET `/api/get_course_data` возвращает карточку без материалов, роль пользователя и `invite_code` (только преподавателю/владельцу/админу; студенту — `null`). GET `/api/get_module_data` возвращает поля `ModuleResponse` и `disciplines` без инвайт-кодов. Создание курса требует `draft`/`published`, код генерирует сервер.

SPA-сборка frontend раздаётся от корня (`GET /` и клиентские маршруты `GET /{full_path}` → `frontend/dist/index.html` как `text/html`; статика `/assets/*`; при отсутствии сборки — 503). Несуществующие маршруты `/api/*` возвращают JSON 404.

| Метод | Путь | Назначение | Успешный ответ |
|---|---|---|---|
| POST | `/api/register` | Register | 201 UserPublicBase |
| POST | `/api/auth` | Authenticate | 200 AuthResponse |
| POST | `/api/demo/start` | Запустить демо-сессию без регистрации | 200 AuthResponse |
| POST | `/api/auth/refresh` | Обновить вход на текущем устройстве | 200 AuthResponse |
| POST | `/api/auth/logout` | Выйти на текущем устройстве | 200 SuccessResponse |
| GET | `/api/auth/sessions` | Посмотреть свои активные устройства | 200 SessionList |
| POST | `/api/auth/change_password` | Сменить пароль | 200 MessageResponse |
| POST | `/api/admin/password_reset` | Выдать одноразовый код восстановления | 200 ResetCodeResponse |
| POST | `/api/auth/reset_password` | Восстановить пароль по коду администратора | 200 MessageResponse |
| PATCH | `/api/admin/account_status` | Заблокировать или разблокировать аккаунт | 200 AccountStatusResponse |
| GET | `/api/get_user_info` | Get User Info | 200 UserProfileResponse |
| PATCH | `/api/update_settings` | Update Settings | 200 UserProfileResponse |
| DELETE | `/api/delete_account` | Деактивировать свой аккаунт | 200 SuccessResponse |
| GET | `/api/get_courses` | Get Courses | 200 array<CourseItem> |
| GET | `/api/get_course_data` | Get Course Data | 200 CourseDataResponse |
| POST | `/api/create_course` | Create Course | 201 CourseCreatedResponse |
| PATCH | `/api/update_course` | Update Course | 200 DisciplineResponse |
| POST | `/api/create_invitation` | Create Invitation | 201 InvitationResponse |
| POST | `/api/accept_invitation` | Accept Invitation | 200 InvitationAcceptance |
| DELETE | `/api/revoke_invitation` | Revoke Invitation | 200 SuccessResponse |
| DELETE | `/api/remove_course_member` | Remove Course Member | 200 SuccessResponse |
| GET | `/api/get_members` | Get Members | 200 array<CourseMemberResponse> |
| GET | `/api/get_modules` | Get Modules | 200 array<ModuleResponse> |
| GET | `/api/get_module_data` | Get Module Data | 200 ModuleDataResponse |
| POST | `/api/create_module` | Create Module | 201 ModuleResponse |
| PATCH | `/api/update_module` | Update Module | 200 ModuleResponse |
| DELETE | `/api/remove_module_member` | Remove Module Member | 200 SuccessResponse |
| GET | `/api/get_materials` | Get Materials | 200 MaterialsResponse |
| GET | `/api/get_material_data` | Get Material Data | 200 MaterialDataResponse |
| POST | `/api/create_material` | Create Material | 201 LessonResponse |
| PATCH | `/api/update_material` | Update Material | 200 LessonResponse |
| DELETE | `/api/delete_material` | Delete Material | 200 SuccessResponse |
| GET | `/api/get_assignments` | Get Assignments | 200 array<CourseAssignmentItem> |
| GET | `/api/get_assignment_data` | Get Assignment Data | 200 AssignmentDataResponse |
| POST | `/api/create_assignment` | Create Assignment | 201 AssignmentResponse |
| PATCH | `/api/update_assignment` | Update Assignment | 200 AssignmentResponse |
| DELETE | `/api/delete_assignment` | Delete Assignment | 200 SuccessResponse |
| GET | `/api/get_calendar` | Get Calendar | 200 object |
| GET | `/api/deadlines` | Get Deadlines | 200 array<DeadlineItem> |
| GET | `/api/assignments/{assignment_id}/students/{student_id}/comments` | Последние 50 сообщений по заданию в порядке отправки | 200 array<AssignmentComment> |
| POST | `/api/assignments/{assignment_id}/students/{student_id}/comments` | Отправить сообщение по заданию независимо от сдачи и оценки | 201 AssignmentComment |
| POST | `/api/submit_work` | Submit Work | 201 SubmissionResponse |
| POST | `/api/assignments/{assignment_id}/submit` | Upload Submission File | 201 SubmissionDataResponse |
| POST | `/api/resubmit_work` | Resubmit Work | 200 SubmissionResponse |
| GET | `/api/get_submissions` | Get Submissions | 200 SubmissionsResponse |
| GET | `/api/submissions/recent` | Get Recent Submissions | 200 array<RecentSubmissionItem> |
| GET | `/api/assignments/{assignment_id}/submissions` | Get Assignment Submissions | 200 array<AssignmentStudentSubmissionResponse> |
| GET | `/api/get_submission_data` | Get Submission Data | 200 SubmissionDataResponse |
| POST | `/api/grade_submission` | Grade Submission | 200 SubmissionResponse |
| POST | `/api/return_submission` | Return Submission | 200 SubmissionResponse |
| GET | `/api/get_grades` | Get Grades | 200 array<GradeResponse> |
| GET | `/api/get_groups` | Get Groups | 200 array<TeamResponse> |
| POST | `/api/create_group` | Create Group | 201 TeamResponse |
| GET | `/api/get_team_members` | Get Team Members | 200 array<CourseMemberResponse> |
| PATCH | `/api/update_group` | Update Group | 200 TeamResponse |
| DELETE | `/api/delete_group` | Delete Group | 200 SuccessResponse |
| POST | `/api/upload_file` | Upload File | 201 FileResponse |
| POST | `/api/materials/{material_id}/upload` | Upload Material File | 201 FileResponse |
| GET | `/api/get_file` | Get File | 200 FileResponse |
| DELETE | `/api/delete_file` | Delete File | 200 SuccessResponse |
| POST | `/api/create_file_upload` | Create File Upload | 201 FileUploadResponse |
| POST | `/api/complete_file_upload` | Complete File Upload | 200 FileResponse |
| GET | `/api/get_file_download` | Get File Download | 200 FileDownloadResponse |
| GET | `/api/files/{file_id}/download` | Download File | 200 text/html |
| GET | `/api/health` | Проверка состояния сервиса | 200 HealthResponse |
| GET | `/` | Spa Root | 200 text/html |
| GET | `/{full_path}` | Spa Fallback | 200 text/html |
