"""API error type and the JSON shape every error response uses."""

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse


class ApiError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: list[dict] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details
        self.headers = headers


def error_response(
    status_code: int,
    code: str,
    message: str,
    headers: dict[str, str] | None = None,
    **extra: object,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message, **extra}},
        headers=headers,
    )


def not_authenticated() -> ApiError:
    return ApiError(401, "not_authenticated", "Authentication is required.")


def forbidden(message: str = "You do not have access to this resource.") -> ApiError:
    return ApiError(403, "forbidden", message)


def not_found(message: str = "Resource not found.") -> ApiError:
    return ApiError(404, "not_found", message)


def conflict(message: str) -> ApiError:
    return ApiError(409, "conflict", message)


def already_registered() -> ApiError:
    return ApiError(409, "already_registered", "This person is already registered here.")


def dni_exists() -> ApiError:
    return ApiError(409, "dni_exists", "Another person already has this document number.")


def cuil_exists() -> ApiError:
    return ApiError(409, "cuil_exists", "Another person already has this CUIL.")


def cuil_dni_mismatch() -> ApiError:
    return ApiError(422, "cuil_dni_mismatch", "The CUIL does not match the document number.")


def cidi_not_ready(missing: list[str]) -> ApiError:
    return ApiError(
        422,
        "cidi_not_ready",
        "CiDi can be chosen once the adhesion is approved and the connection is complete.",
        details=[{"field": name, "message": "missing"} for name in missing],
    )


def cidi_level_needed() -> ApiError:
    return ApiError(
        403, "cidi_level_needed", "This needs a CiDi account whose identity is verified (level 2)."
    )


def resident_level_needed() -> ApiError:
    return ApiError(
        403, "resident_level_needed", "This needs a CiDi account whose identity is verified."
    )


def resident_without_name() -> ApiError:
    return ApiError(409, "resident_without_name", "CiDi did not say the person's name.")


def cidi_sign_in_unavailable() -> ApiError:
    return ApiError(
        409, "cidi_sign_in_unavailable", "This installation cannot sign people in with CiDi."
    )


def secrets_key_missing() -> ApiError:
    return ApiError(
        409, "secrets_key_missing", "This installation has no key to keep secrets with."
    )


def household_has_head() -> ApiError:
    return ApiError(409, "household_has_head", "This household already has a head.")


def in_another_household() -> ApiError:
    return ApiError(409, "in_another_household", "This person belongs to another household.")


def in_use(message: str = "The resource is referenced by other records.") -> ApiError:
    return ApiError(409, "in_use", message)


def invalid_reference(message: str) -> ApiError:
    return ApiError(422, "invalid_reference", message)


def validation_error(message: str) -> ApiError:
    return ApiError(422, "validation_error", message)


def invalid_transition(message: str) -> ApiError:
    return ApiError(409, "invalid_transition", message)


def process_state(message: str) -> ApiError:
    return ApiError(409, "process_state", message)


def offer_exists() -> ApiError:
    return ApiError(409, "offer_exists", "They already made an offer.")


def case_not_open() -> ApiError:
    return ApiError(409, "case_not_open", "The complaint is no longer open.")


def municipality_suspended() -> ApiError:
    return ApiError(403, "municipality_suspended", "This municipality is suspended.")


def municipality_not_suspended() -> ApiError:
    return ApiError(
        409, "municipality_not_suspended", "Only a suspended municipality can be deleted."
    )


def municipality_not_exported() -> ApiError:
    return ApiError(
        409,
        "municipality_not_exported",
        "Export the municipality after suspending it: it cannot be recovered otherwise.",
    )


def name_mismatch() -> ApiError:
    return ApiError(422, "name_mismatch", "The name typed is not the municipality's.")


def future_month() -> ApiError:
    return ApiError(422, "future_month", "A month that has not started cannot be given a status.")


def meeting_closed() -> ApiError:
    return ApiError(409, "meeting_closed", "The meeting is closed: its minutes are frozen.")


def meeting_not_closed() -> ApiError:
    return ApiError(409, "meeting_not_closed", "The meeting has no minutes until it is closed.")


def meeting_already_open() -> ApiError:
    return ApiError(409, "meeting_already_open", "Close the open meeting before preparing another.")


def meeting_before_last() -> ApiError:
    return ApiError(422, "meeting_before_last", "A meeting cannot be dated before the last one.")


def agenda_changed() -> ApiError:
    return ApiError(409, "agenda_changed", "The proposed agenda changed. Load it again.")


def commitment_finished() -> ApiError:
    return ApiError(409, "commitment_finished", "The commitment is no longer open.")


def invalid_token() -> ApiError:
    return ApiError(410, "invalid_token", "The link is not valid: it expired or was already used.")


def too_many_requests() -> ApiError:
    return ApiError(429, "too_many_requests", "Too many requests. Try again later.")


def month_not_over() -> ApiError:
    return ApiError(422, "month_not_over", "Only a month that has ended can be closed.")


def not_aggregate() -> ApiError:
    return ApiError(
        422, "not_aggregate", "Only indicators declared aggregate in the catalogue are published."
    )


def dashboard_not_published() -> ApiError:
    return ApiError(422, "dashboard_not_published", "Publish the dashboard before its indicators.")


def communication_url_taken() -> ApiError:
    return ApiError(409, "communication_url_taken", "A post with that address is already loaded.")


def achievement_unknown() -> ApiError:
    return ApiError(
        404, "achievement_unknown", "No achievement of that kind and reference is on offer."
    )


def achievement_dismissed() -> ApiError:
    return ApiError(
        409, "achievement_dismissed", "The achievement was dismissed: restore it first."
    )


def achievement_told() -> ApiError:
    return ApiError(409, "achievement_told", "A post already tells it: unlink the posts first.")


def communication_personal_data() -> ApiError:
    return ApiError(
        422,
        "communication_personal_data",
        "The summary of a post names a person of the registry or a document number.",
    )


def personal_data() -> ApiError:
    return ApiError(
        422,
        "personal_data",
        "A comment of the report names a person or a document number of the registry.",
    )


def published_personal_data() -> ApiError:
    return ApiError(
        422,
        "published_personal_data",
        "Something published names a person or a document number of the registry.",
    )


def catalog_personal_data() -> ApiError:
    return ApiError(
        422,
        "catalog_personal_data",
        "A text of the catalogue names a person or a document number of the registry.",
    )


def catalog_not_ready() -> ApiError:
    return ApiError(
        422,
        "catalog_not_ready",
        "Save who publishes the catalogue and where to write to them before its datasets.",
    )


def dataset_file_invalid(details: list[dict]) -> ApiError:
    return ApiError(422, "dataset_file_invalid", "The file was not read: it has errors.", details)


def dataset_needs_review(columns: list[str]) -> ApiError:
    return ApiError(
        422,
        "dataset_needs_review",
        "Some columns look like data of people: say that they may be published.",
        details=[{"field": name, "message": "personal"} for name in columns],
    )


def dataset_unchanged() -> ApiError:
    return ApiError(409, "dataset_unchanged", "The dataset already has exactly this.")


def dataset_not_uploadable() -> ApiError:
    return ApiError(
        409,
        "dataset_not_uploadable",
        "The platform works this dataset out: it is corrected in its dashboards.",
    )


def table_changed() -> ApiError:
    return ApiError(
        409, "table_changed", "Somebody else changed it in the meantime. Load it again."
    )


def table_names_someone(details: list[dict]) -> ApiError:
    return ApiError(
        422,
        "table_names_someone",
        "Some texts name a person: an official or somebody of the registry.",
        details,
    )


def not_a_pdf() -> ApiError:
    return ApiError(422, "not_a_pdf", "The document has to be a PDF.")


def document_too_large(limit: int) -> ApiError:
    return ApiError(
        413, "document_too_large", f"The document is larger than {limit // (1024 * 1024)} MB."
    )


def ordinance_needs_document() -> ApiError:
    return ApiError(
        422, "ordinance_needs_document", "Attach the ordinance or say where it is published."
    )


def nothing_published() -> ApiError:
    return ApiError(
        409,
        "nothing_published",
        "None of the four datasets is published: there is nothing to give.",
    )


def version_is_current() -> ApiError:
    return ApiError(
        409,
        "version_is_current",
        "The files of the last version stay with it: publish another or hide the dataset.",
    )


def slug_taken() -> ApiError:
    return ApiError(409, "slug_taken", "Another municipality already uses this public address.")


def rate_limited(retry_after: int) -> ApiError:
    return ApiError(
        429,
        "rate_limited",
        "Too many requests; try again in a moment.",
        headers={"Retry-After": str(retry_after)},
    )


def too_many_complaints(retry_after: int) -> ApiError:
    return ApiError(
        429,
        "too_many_complaints",
        "Too many complaints were sent; try again later.",
        headers={"Retry-After": str(retry_after)},
    )


def too_many_answers(retry_after: int) -> ApiError:
    return ApiError(
        429,
        "too_many_answers",
        "Too many answers were sent; try again later.",
        headers={"Retry-After": str(retry_after)},
    )


def already_answered() -> ApiError:
    return ApiError(409, "already_answered", "This survey was already answered from here.")


def survey_not_draft() -> ApiError:
    return ApiError(409, "survey_not_draft", "What a survey asks cannot change once it is open.")


def survey_not_open() -> ApiError:
    return ApiError(409, "survey_not_open", "The survey is not open.")


def offer_not_open() -> ApiError:
    return ApiError(409, "offer_not_open", "The offer is filled or closed.")


def already_applied() -> ApiError:
    return ApiError(409, "already_applied", "This person already applied to the offer.")


def survey_incomplete() -> ApiError:
    return ApiError(422, "survey_incomplete", "The survey has no questions.")


def submission_refused() -> ApiError:
    return ApiError(422, "submission_refused", "It does not look like a person filled in the form.")


def photo_invalid() -> ApiError:
    return ApiError(422, "photo_invalid", "The photo has to be a JPEG, PNG or WebP image.")


def photo_too_large(limit: int) -> ApiError:
    return ApiError(
        413, "photo_too_large", f"The photo is larger than {limit // (1024 * 1024)} MB."
    )


def photos_closed() -> ApiError:
    return ApiError(409, "photos_closed", "No more photos can be added to this complaint.")


def inspection_photos_closed() -> ApiError:
    return ApiError(409, "photos_closed", "No more photos can be added to this inspection.")


def visit_closed() -> ApiError:
    return ApiError(409, "visit_closed", "A visit that was made cannot be dropped.")


def invalid_location(message: str) -> ApiError:
    return ApiError(422, "invalid_location", message)


def cidi_level_in_person() -> ApiError:
    return ApiError(
        422,
        "cidi_level_in_person",
        "A procedure done only in person has no CiDi level.",
    )


def map_api_key_required() -> ApiError:
    return ApiError(422, "map_api_key_required", "This map needs a key from its provider.")


def invalid_area(message: str) -> ApiError:
    return ApiError(422, "invalid_area", message)


def invalid_boundary(message: str) -> ApiError:
    return ApiError(422, "invalid_boundary", message)


def zone_not_closed() -> ApiError:
    return ApiError(
        422, "zone_not_closed", "The boundary is not closed: its last corner must be its first one."
    )


def zone_self_intersects(reason: str) -> ApiError:
    return ApiError(422, "zone_self_intersects", f"The boundary crosses itself: {reason}.")


def zone_name_exists() -> ApiError:
    return ApiError(409, "zone_name_exists", "Another zone already has this name.")


def zone_changed() -> ApiError:
    return ApiError(
        409, "zone_changed", "Somebody else changed the boundary of this zone in the meantime."
    )


def zone_file_invalid(details: list[dict]) -> ApiError:
    return ApiError(
        422, "zone_file_invalid", "The file was not imported: some zones have problems.", details
    )


def zone_file_too_large(limit: int) -> ApiError:
    return ApiError(
        413, "zone_file_too_large", f"The file is larger than {limit // (1024 * 1024)} MB."
    )


def map_layer_too_large(megabytes: float, limit_mb: int) -> ApiError:
    return ApiError(
        409,
        "map_layer_too_large",
        f"The layer takes {megabytes:.1f} MB, more than the {limit_mb} MB the municipality "
        "allows for stored layers.",
    )


def map_views_limit(limit: int) -> ApiError:
    return ApiError(409, "map_views_limit", f"A member can keep at most {limit} saved views.")


def map_area_unknown() -> ApiError:
    return ApiError(
        409,
        "map_area_unknown",
        "The municipality has neither its urban radius nor zones: there is no area to ask for.",
    )


# Why a file cannot be read as a spreadsheet, for whoever reads the API's answer.
_IMPORT_FILE_REASONS = {
    "old_excel": "It is in the old Excel format (.xls): save it as .xlsx or .csv.",
    "not_a_spreadsheet": "It is not a spreadsheet (.xlsx or .csv).",
    "empty": "It has no rows.",
    "too_large": "It is larger than {limit} MB.",
    "too_many_rows": "It has more than {limit} rows.",
    "too_many_columns": "It has more than {limit} columns.",
}


def import_file_invalid(reason: str, **params: int) -> ApiError:
    message = _IMPORT_FILE_REASONS[reason].format(**params)
    return ApiError(413 if reason == "too_large" else 422, f"import_file_{reason}", message)


def import_running() -> ApiError:
    return ApiError(409, "import_running", "The file is being loaded or undone: wait for it.")


def import_finished() -> ApiError:
    return ApiError(409, "import_finished", "The import was already applied, undone or abandoned.")


def import_not_ready() -> ApiError:
    return ApiError(422, "import_not_ready", "The file has nothing to load yet.")


def import_outdated() -> ApiError:
    return ApiError(
        409, "import_outdated", "The data changed since the file was checked. Review it again."
    )


def import_changed() -> ApiError:
    return ApiError(
        409,
        "import_changed",
        "Some of what the import loaded was changed or used since, so it cannot be undone.",
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def handle_api_error(request: Request, exc: ApiError) -> JSONResponse:
        extra = {} if exc.details is None else {"details": exc.details}
        return error_response(exc.status_code, exc.code, exc.message, headers=exc.headers, **extra)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details = [
            {"field": ".".join(str(part) for part in error["loc"][1:]), "message": error["msg"]}
            for error in exc.errors()
        ]
        return error_response(
            422, "validation_error", "The request is not valid.", details=jsonable_encoder(details)
        )


def assistant_unavailable() -> ApiError:
    return ApiError(
        403, "assistant_unavailable", "The assistant is not available for this municipality."
    )


def assistant_limit() -> ApiError:
    return ApiError(429, "assistant_limit", "The limit of the assistant for today was reached.")


def report_not_ready() -> ApiError:
    return ApiError(409, "report_not_ready", "There is no report of today to ask about yet.")


def answer_pending() -> ApiError:
    return ApiError(409, "answer_pending", "The assistant is still answering the last question.")


def conversation_outdated() -> ApiError:
    return ApiError(
        409, "conversation_outdated", "This conversation is about data that has been replaced."
    )
