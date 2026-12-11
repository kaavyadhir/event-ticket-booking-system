"""Authentication endpoints."""

from fastapi import APIRouter, status

from app.api.dependencies import AuthServiceDep, CurrentUser
from app.schemas import AuthResponse, LoginRequest, RegisterRequest, UserResponse

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new account",
)
def register(body: RegisterRequest, auth: AuthServiceDep) -> AuthResponse:
    """Create an account and return an access token for it.

    New accounts are always ordinary users. Administrators are created by the
    seed script, so this endpoint cannot be used to grant yourself admin
    rights.
    """
    result = auth.register(
        email=body.email, password=body.password, full_name=body.full_name
    )

    return AuthResponse(
        user=UserResponse.of(result.user),
        access_token=result.token,
        expires_in=result.expires_in_seconds,
    )


@router.post("/login", response_model=AuthResponse, summary="Sign in")
def login(body: LoginRequest, auth: AuthServiceDep) -> AuthResponse:
    """Exchange email and password for an access token."""
    result = auth.login(email=body.email, password=body.password)

    return AuthResponse(
        user=UserResponse.of(result.user),
        access_token=result.token,
        expires_in=result.expires_in_seconds,
    )


@router.get("/me", response_model=UserResponse, summary="The signed-in user")
def me(user: CurrentUser) -> UserResponse:
    """Who the current token belongs to.

    The frontend keeps the token in local storage between visits and calls
    this on startup to confirm it is still valid before showing a signed-in
    interface.
    """
    return UserResponse.of(user)
