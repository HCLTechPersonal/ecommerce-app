from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint, create_engine, func, or_, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker


BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DEFAULT_DATABASE_URL = "sqlite:///./ecommerce.db"
TOKEN_TTL_HOURS = 24


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(nullable=False)
    password_hash: Mapped[str] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC), nullable=False)

    tokens: Mapped[list["AuthToken"]] = relationship(back_populates="user", cascade="all, delete-orphan")
    orders: Mapped[list["Order"]] = relationship(back_populates="user")
    ratings: Mapped[list["Rating"]] = relationship(back_populates="user")


class AuthToken(Base):
    __tablename__ = "auth_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(unique=True, index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC), nullable=False)

    user: Mapped[User] = relationship(back_populates="tokens")


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(nullable=False, index=True)
    slug: Mapped[str] = mapped_column(unique=True, index=True, nullable=False)
    description: Mapped[str] = mapped_column(nullable=False)
    category: Mapped[str] = mapped_column(index=True, nullable=False)
    price_cents: Mapped[int] = mapped_column(nullable=False)
    currency: Mapped[str] = mapped_column(default="USD", nullable=False)
    inventory: Mapped[int] = mapped_column(default=0, nullable=False)
    image_url: Mapped[str] = mapped_column(nullable=False)
    average_rating: Mapped[float] = mapped_column(default=0.0, nullable=False)
    rating_count: Mapped[int] = mapped_column(default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC), nullable=False)

    ratings: Mapped[list["Rating"]] = relationship(back_populates="product", cascade="all, delete-orphan")


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    status: Mapped[str] = mapped_column(default="confirmed", nullable=False)
    total_cents: Mapped[int] = mapped_column(nullable=False)
    shipping_name: Mapped[str] = mapped_column(nullable=False)
    shipping_address: Mapped[str] = mapped_column(nullable=False)
    shipping_city: Mapped[str] = mapped_column(nullable=False)
    shipping_state: Mapped[str] = mapped_column(nullable=False)
    shipping_postal_code: Mapped[str] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC), nullable=False)

    user: Mapped[User] = relationship(back_populates="orders")
    items: Mapped[list["OrderItem"]] = relationship(back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), nullable=False)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False)
    product_name: Mapped[str] = mapped_column(nullable=False)
    quantity: Mapped[int] = mapped_column(nullable=False)
    unit_price_cents: Mapped[int] = mapped_column(nullable=False)
    line_total_cents: Mapped[int] = mapped_column(nullable=False)

    order: Mapped[Order] = relationship(back_populates="items")


class Rating(Base):
    __tablename__ = "ratings"
    __table_args__ = (
        CheckConstraint("score >= 1 AND score <= 5", name="rating_score_range"),
        UniqueConstraint("product_id", "user_id", name="one_rating_per_user_per_product"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    score: Mapped[int] = mapped_column(nullable=False)
    comment: Mapped[str] = mapped_column(default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(UTC), nullable=False)

    product: Mapped[Product] = relationship(back_populates="ratings")
    user: Mapped[User] = relationship(back_populates="ratings")


EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class RegisterRequest(BaseModel):
    email: str = Field(pattern=EMAIL_PATTERN, max_length=254)
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(pattern=EMAIL_PATTERN, max_length=254)
    password: str = Field(min_length=8, max_length=128)


class UserResponse(BaseModel):
    id: int
    email: str
    full_name: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: UserResponse


class ProductResponse(BaseModel):
    id: int
    name: str
    slug: str
    description: str
    category: str
    price_cents: int
    price: str
    currency: str
    inventory: int
    image_url: str
    average_rating: float
    rating_count: int


class ShippingRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    address: str = Field(min_length=5, max_length=240)
    city: str = Field(min_length=2, max_length=80)
    state: str = Field(min_length=2, max_length=80)
    postal_code: str = Field(min_length=3, max_length=20)


class OrderItemRequest(BaseModel):
    product_id: int
    quantity: int = Field(ge=1, le=25)


class CreateOrderRequest(BaseModel):
    items: list[OrderItemRequest] = Field(min_length=1, max_length=25)
    shipping: ShippingRequest


class OrderItemResponse(BaseModel):
    product_id: int
    product_name: str
    quantity: int
    unit_price_cents: int
    line_total_cents: int


class OrderResponse(BaseModel):
    id: int
    status: str
    total_cents: int
    total: str
    created_at: datetime
    items: list[OrderItemResponse]


class RatingRequest(BaseModel):
    score: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=500)

    @field_validator("score", mode="before")
    @classmethod
    def validate_score(cls, value: object) -> object:
        """Accept integer scores only; return a clear error for malformed API input."""
        if isinstance(value, bool):
            raise ValueError("Score must be an integer from 1 to 5.")
        if isinstance(value, int):
            return value
        if isinstance(value, str):
            normalized = value.strip()
            if normalized.isdecimal():
                return int(normalized)
        raise ValueError("Score must be an integer from 1 to 5.")


class RatingResponse(BaseModel):
    id: int
    product_id: int
    user_name: str
    score: int
    comment: str
    created_at: datetime
    updated_at: datetime


def normalize_database_url(database_url: str) -> str:
    if database_url.startswith("postgres://"):
        return database_url.replace("postgres://", "postgresql+psycopg://", 1)
    if database_url.startswith("postgresql://"):
        return database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    if database_url.startswith("mysql://"):
        return database_url.replace("mysql://", "mysql+pymysql://", 1)
    return database_url


def make_engine(database_url: str) -> Engine:
    normalized_url = normalize_database_url(database_url)
    connect_args = {"check_same_thread": False} if normalized_url.startswith("sqlite") else {}
    return create_engine(normalized_url, connect_args=connect_args, future=True)


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    iterations = 260_000
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations)
    return f"pbkdf2_sha256${iterations}${salt}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algorithm, iterations, salt, expected = stored_hash.split("$", 3)
    except ValueError:
        return False
    if algorithm != "pbkdf2_sha256":
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), int(iterations))
    return hmac.compare_digest(digest.hex(), expected)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def format_money(price_cents: int, currency: str = "USD") -> str:
    symbol = "$" if currency == "USD" else f"{currency} "
    return f"{symbol}{price_cents / 100:.2f}"


def product_to_response(product: Product) -> ProductResponse:
    return ProductResponse(
        id=product.id,
        name=product.name,
        slug=product.slug,
        description=product.description,
        category=product.category,
        price_cents=product.price_cents,
        price=format_money(product.price_cents, product.currency),
        currency=product.currency,
        inventory=product.inventory,
        image_url=product.image_url,
        average_rating=round(product.average_rating, 2),
        rating_count=product.rating_count,
    )


def order_to_response(order: Order) -> OrderResponse:
    return OrderResponse(
        id=order.id,
        status=order.status,
        total_cents=order.total_cents,
        total=format_money(order.total_cents),
        created_at=order.created_at,
        items=[
            OrderItemResponse(
                product_id=item.product_id,
                product_name=item.product_name,
                quantity=item.quantity,
                unit_price_cents=item.unit_price_cents,
                line_total_cents=item.line_total_cents,
            )
            for item in order.items
        ],
    )


def rating_to_response(rating: Rating) -> RatingResponse:
    return RatingResponse(
        id=rating.id,
        product_id=rating.product_id,
        user_name=rating.user.full_name,
        score=rating.score,
        comment=rating.comment,
        created_at=rating.created_at,
        updated_at=rating.updated_at,
    )


def seed_products(db: Session) -> None:
    existing_count = db.scalar(select(func.count(Product.id)))
    if existing_count:
        return

    products = [
        Product(
            name="AeroPress Coffee Maker",
            slug="aeropress-coffee-maker",
            description="Compact immersion coffee brewer for smooth cups at home, office, or travel.",
            category="Kitchen",
            price_cents=3995,
            inventory=42,
            image_url="/static/images/aeropress.svg",
        ),
        Product(
            name="Noise Cancelling Headphones",
            slug="noise-cancelling-headphones",
            description="Wireless over-ear headphones with active noise cancellation and 32-hour battery life.",
            category="Electronics",
            price_cents=12999,
            inventory=18,
            image_url="/static/images/headphones.svg",
        ),
        Product(
            name="Ergonomic Desk Lamp",
            slug="ergonomic-desk-lamp",
            description="Dimmable LED desk lamp with warm and cool modes, designed for focused work.",
            category="Home Office",
            price_cents=6499,
            inventory=27,
            image_url="/static/images/lamp.svg",
        ),
        Product(
            name="Trail Runner Backpack",
            slug="trail-runner-backpack",
            description="Lightweight 18L backpack with breathable straps, laptop sleeve, and weather shell.",
            category="Travel",
            price_cents=7499,
            inventory=15,
            image_url="/static/images/backpack.svg",
        ),
        Product(
            name="Ceramic Dinner Set",
            slug="ceramic-dinner-set",
            description="Twelve-piece stoneware dinner set with a durable satin glaze.",
            category="Kitchen",
            price_cents=8999,
            inventory=22,
            image_url="/static/images/dinner-set.svg",
        ),
        Product(
            name="Smart Fitness Band",
            slug="smart-fitness-band",
            description="Water-resistant fitness tracker with heart-rate monitoring, sleep insights, and GPS sync.",
            category="Electronics",
            price_cents=5999,
            inventory=31,
            image_url="/static/images/fitness-band.svg",
        ),
    ]
    db.add_all(products)
    db.commit()


def recalculate_product_rating(db: Session, product_id: int) -> None:
    rating_stats = db.execute(
        select(func.avg(Rating.score), func.count(Rating.id)).where(Rating.product_id == product_id)
    ).one()
    product = db.get(Product, product_id)
    if product is None:
        return
    product.average_rating = float(rating_stats[0] or 0.0)
    product.rating_count = int(rating_stats[1] or 0)


def create_app(database_url: str | None = None) -> FastAPI:
    engine = make_engine(database_url or os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL))
    SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        Base.metadata.create_all(bind=engine)
        with SessionLocal() as db:
            seed_products(db)
        yield

    app = FastAPI(
        title="Ecommerce API",
        description="Product catalog, authentication, orders, and ratings.",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    def get_db() -> Session:
        with SessionLocal() as db:
            yield db

    def current_user(
        authorization: Annotated[str | None, Header()] = None,
        db: Session = Depends(get_db),
    ) -> User:
        if not authorization or not authorization.lower().startswith("bearer "):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token")

        raw_token = authorization.split(" ", 1)[1].strip()
        auth_token = db.scalar(select(AuthToken).where(AuthToken.token_hash == hash_token(raw_token)))
        now = datetime.now(UTC)
        if auth_token is None or auth_token.expires_at.replace(tzinfo=UTC) <= now:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")
        return auth_token.user

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/auth/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
    def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> TokenResponse:
        existing = db.scalar(select(User).where(User.email == payload.email.lower()))
        if existing:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered")

        user = User(
            email=payload.email.lower(),
            full_name=payload.full_name.strip(),
            password_hash=hash_password(payload.password),
        )
        db.add(user)
        db.flush()

        token = f"ecs_{secrets.token_urlsafe(32)}"
        expires_at = datetime.now(UTC) + timedelta(hours=TOKEN_TTL_HOURS)
        db.add(AuthToken(token_hash=hash_token(token), user_id=user.id, expires_at=expires_at))
        db.commit()
        db.refresh(user)
        return TokenResponse(
            access_token=token,
            expires_at=expires_at,
            user=UserResponse(id=user.id, email=user.email, full_name=user.full_name),
        )

    @app.post("/api/auth/login", response_model=TokenResponse)
    def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
        user = db.scalar(select(User).where(User.email == payload.email.lower()))
        if user is None or not verify_password(payload.password, user.password_hash):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

        token = f"ecs_{secrets.token_urlsafe(32)}"
        expires_at = datetime.now(UTC) + timedelta(hours=TOKEN_TTL_HOURS)
        db.add(AuthToken(token_hash=hash_token(token), user_id=user.id, expires_at=expires_at))
        db.commit()
        return TokenResponse(
            access_token=token,
            expires_at=expires_at,
            user=UserResponse(id=user.id, email=user.email, full_name=user.full_name),
        )

    @app.get("/api/me", response_model=UserResponse)
    def me(user: User = Depends(current_user)) -> UserResponse:
        return UserResponse(id=user.id, email=user.email, full_name=user.full_name)

    @app.get("/api/products", response_model=list[ProductResponse])
    def list_products(
        search: Annotated[str | None, Query(max_length=80)] = None,
        category: str | None = None,
        min_price: Annotated[int | None, Query(ge=0)] = None,
        max_price: Annotated[int | None, Query(ge=0)] = None,
        sort: str = "name",
        db: Session = Depends(get_db),
    ) -> list[ProductResponse]:
        query = select(Product).where(Product.is_active.is_(True))

        if search:
            pattern = f"{search.strip()}%"
            query = query.where(or_(Product.name.ilike(pattern), Product.description.ilike(pattern)))
        if category:
            query = query.where(Product.category == category)
        if min_price is not None:
            query = query.where(Product.price_cents >= min_price)
        if max_price is not None:
            query = query.where(Product.price_cents <= max_price)

        sort_options = {
            "name": Product.name.asc(),
            "price_asc": Product.price_cents.asc(),
            "price_desc": Product.price_cents.desc(),
            "rating": Product.average_rating.desc(),
            "newest": Product.created_at.desc(),
        }
        query = query.order_by(sort_options.get(sort, Product.name.asc()))
        products = db.scalars(query).all()
        return [product_to_response(product) for product in products]

    @app.get("/api/products/{slug}", response_model=ProductResponse)
    def product_detail(slug: str, db: Session = Depends(get_db)) -> ProductResponse:
        product = db.scalar(select(Product).where(Product.slug == slug, Product.is_active.is_(True)))
        if product is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
        return product_to_response(product)

    @app.post("/api/orders", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
    def create_order(
        payload: CreateOrderRequest,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ) -> OrderResponse:
        requested_quantities: dict[int, int] = {}
        for item in payload.items:
            requested_quantities[item.product_id] = requested_quantities.get(item.product_id, 0) + item.quantity

        products = db.scalars(
            select(Product).where(Product.id.in_(requested_quantities.keys()), Product.is_active.is_(True))
        ).all()
        product_by_id = {product.id: product for product in products}
        missing_ids = sorted(set(requested_quantities) - set(product_by_id))
        if missing_ids:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Products not found: {', '.join(str(product_id) for product_id in missing_ids)}",
            )

        for product_id, quantity in requested_quantities.items():
            product = product_by_id[product_id]
            if product.inventory < quantity:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Only {product.inventory} units available for {product.name}",
                )

        total_cents = sum(product_by_id[product_id].price_cents * quantity for product_id, quantity in requested_quantities.items())
        order = Order(
            user_id=user.id,
            total_cents=total_cents,
            shipping_name=payload.shipping.name.strip(),
            shipping_address=payload.shipping.address.strip(),
            shipping_city=payload.shipping.city.strip(),
            shipping_state=payload.shipping.state.strip(),
            shipping_postal_code=payload.shipping.postal_code.strip(),
        )
        db.add(order)
        db.flush()

        for product_id, quantity in requested_quantities.items():
            product = product_by_id[product_id]
            line_total = product.price_cents * quantity
            product.inventory -= quantity
            db.add(
                OrderItem(
                    order_id=order.id,
                    product_id=product.id,
                    product_name=product.name,
                    quantity=quantity,
                    unit_price_cents=product.price_cents,
                    line_total_cents=line_total,
                )
            )

        db.commit()
        db.refresh(order)
        return order_to_response(order)

    @app.get("/api/orders", response_model=list[OrderResponse])
    def list_orders(
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ) -> list[OrderResponse]:
        orders = db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.created_at.desc())).all()
        return [order_to_response(order) for order in orders]

    @app.post("/api/products/{product_id}/ratings", response_model=RatingResponse, status_code=status.HTTP_201_CREATED)
    def rate_product(
        product_id: int,
        payload: RatingRequest,
        db: Session = Depends(get_db),
        user: User = Depends(current_user),
    ) -> RatingResponse:
        product = db.get(Product, product_id)
        if product is None or not product.is_active:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")

        rating = db.scalar(select(Rating).where(Rating.product_id == product_id, Rating.user_id == user.id))
        now = datetime.now(UTC)
        if rating is None:
            rating = Rating(
                product_id=product_id,
                user_id=user.id,
                score=payload.score,
                comment=payload.comment.strip(),
                created_at=now,
                updated_at=now,
            )
            db.add(rating)
        else:
            rating.score = payload.score
            rating.comment = payload.comment.strip()
            rating.updated_at = now

        db.flush()
        recalculate_product_rating(db, product_id)
        db.commit()
        db.refresh(rating)
        return rating_to_response(rating)

    @app.get("/api/products/{product_id}/ratings", response_model=list[RatingResponse])
    def list_ratings(product_id: int, db: Session = Depends(get_db)) -> list[RatingResponse]:
        product = db.get(Product, product_id)
        if product is None or not product.is_active:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
        ratings = db.scalars(select(Rating).where(Rating.product_id == product_id).order_by(Rating.updated_at.desc())).all()
        return [rating_to_response(rating) for rating in ratings]

    return app


app = create_app()
