import re
import uuid
from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import EmailStr, field_validator
from enum import Enum
from sqlalchemy import JSON, Column, String, DateTime, UniqueConstraint
from sqlmodel import Field, Relationship, SQLModel


# Shared properties
class UserPermission(str, Enum):
    SUPERUSER = "superuser"
    GUEST = "guest"
    COLLECTOR = "collector"


class UserBase(SQLModel):
    email: EmailStr = Field(unique=True, index=True, max_length=255)
    is_active: bool = False  # Changed to False by default - users must confirm email
    permissions: UserPermission = Field(
        default=UserPermission.GUEST,
        sa_column=Column(String(length=255), nullable=False),
    )
    full_name: Optional[str] = Field(default=None, max_length=255)


# Properties to receive via API on creation
class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=40)


class UserRegister(SQLModel):
    email: EmailStr = Field(max_length=255)
    password: str = Field(min_length=8, max_length=40)
    full_name: Optional[str] = Field(default=None, max_length=255)


# Properties to receive via API on update, all are optional
class UserUpdate(UserBase):
    email: Optional[EmailStr] = Field(default=None, max_length=255)  # type: ignore
    password: Optional[str] = Field(default=None, min_length=8, max_length=40)


class UserUpdateMe(SQLModel):
    full_name: Optional[str] = Field(default=None, max_length=255)
    email: EmailStr | None = Field(default=None, max_length=255)


class UpdatePassword(SQLModel):
    current_password: str = Field(min_length=8, max_length=40)
    new_password: str = Field(min_length=8, max_length=40)


# Database model, database table inferred from class name
class User(UserBase, table=True):  # type: ignore[call-arg]
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    hashed_password: str
    items: list["Item"] = Relationship(back_populates="owner")


# Properties to return via API, id is always required
class UserPublic(UserBase):
    id: uuid.UUID


class UsersPublic(SQLModel):
    data: list[UserPublic]
    count: int


class ItemSubheading(SQLModel):
    text: str = ""
    show_on_card: bool = False


# Filament material types, assignable to items for colour display
class FilamentMaterial(str, Enum):
    PLA = "PLA"
    PETG = "PETG"
    ABS = "ABS"
    ASA = "ASA"
    TPU = "TPU"
    PC = "PC"
    NYLON = "Nylon"
    PVA = "PVA"
    OTHER = "Other"


# Bambu EU store product slugs that can be imported; matches BAMBU_PRODUCTS keys
BambuProductKey = Literal[
    "petg-basic", "pla-basic", "pla-matte", "pla-translucent", "tpu-95a-hf"
]


# Shared properties
class ItemBase(SQLModel):
    title: str = Field(min_length=1, max_length=255)
    description: Optional[str] = Field(default=None)
    subheadings: list[ItemSubheading] = Field(
        default_factory=list, sa_column=Column(JSON)
    )
    products: list[BambuProductKey] = Field(
        default_factory=list, sa_column=Column(JSON)
    )
    images: Optional[str] = Field(default=None)  # Store as comma-separated string
    certificate: Optional[str] = Field(default=None)
    price: float = Field(default=0.0, ge=0)  # Price in EUR
    is_sold: bool = Field(default=False)
    display_order: int = Field(default=0)  # Position of the item on the home page and gallery
    # Original/Variant linkage
    is_original: bool = Field(default=True)
    variant_of: Optional[uuid.UUID] = Field(default=None, foreign_key="item.id")


    def get_images(self) -> list[str]:
        return self.images.split(",") if self.images else []

    def set_images(self, images: list[str]) -> None:
        self.images = ",".join(images)


# Properties to receive on item creation
class ItemCreate(ItemBase):
    @classmethod
    def model_validate(cls, obj=None, *, from_attributes=False, context=None):  # type: ignore[override]
        model = super().model_validate(obj, from_attributes=from_attributes, context=context)
        # Enforce: if not original, must point to an original item id
        if model.is_original is False and model.variant_of is None:
            raise ValueError("variant_of must be provided when is_original is false")
        return model


# Properties to receive on item update
class ItemUpdate(ItemBase):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)  # type: ignore


# Database model, database table inferred from class name
class Item(ItemBase, table=True):  # type: ignore[call-arg]
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    title: str = Field(max_length=255)
    owner_id: uuid.UUID = Field(foreign_key="user.id", nullable=False)
    owner: Optional[User] = Relationship(back_populates="items")
    item_images: list["ItemImage"] = Relationship(
        back_populates="item",
        sa_relationship_kwargs={
            "cascade": "all, delete-orphan",
            "order_by": "ItemImage.display_order, ItemImage.created_at",
        }
    )


# Properties to return via API, id is always required
class ItemPublic(ItemBase):
    id: uuid.UUID
    owner_id: uuid.UUID
    image_urls: list[str] = []  # URLs/paths to images from Image table

    @classmethod
    def from_item(cls, item: "Item", base_url: str = "") -> "ItemPublic":
        """Create ItemPublic from Item with image URLs."""
        from app.core.config import settings
        import logging

        logger = logging.getLogger(__name__)

        image_urls = []
        if hasattr(item, 'item_images') and item.item_images:
            logger.info(f"Processing {len(item.item_images)} images for item {item.id}, environment: {settings.ENVIRONMENT}")
            for img in item.item_images:
                # Storage module now returns proper URLs for both local and CDN
                # Local: http://localhost:8000/uploads/images/filename.webp
                # CDN: https://zone.b-cdn.net/images/filename.webp
                # Just use the stored path directly
                logger.info(f"Image {img.id}: using path={img.path}")
                image_urls.append(img.path)

        return cls(
            id=item.id,
            owner_id=item.owner_id,
            title=item.title,
            description=item.description,
            subheadings=item.subheadings or [],
            products=item.products or [],
            images=item.images,
            certificate=item.certificate,
            price=item.price,
            is_sold=item.is_sold,
            display_order=item.display_order,
            is_original=item.is_original,
            variant_of=item.variant_of,
            image_urls=image_urls
        )


class ItemWithPermissions(SQLModel):
    """Item data with edit permissions"""
    item: ItemPublic
    can_edit: bool = False


class ItemsPublic(SQLModel):
    data: list[ItemPublic]
    count: int


# Generic message
class Message(SQLModel):
    message: str


# JSON payload containing access token
class Token(SQLModel):
    access_token: str
    token_type: str = "bearer"


# Contents of JWT token
class TokenPayload(SQLModel):
    sub: Optional[str] = None


class NewPassword(SQLModel):
    token: str
    new_password: str = Field(min_length=8, max_length=40)


class EmailConfirmation(SQLModel):
    token: str


# Shared properties for Image
class ImageBase(SQLModel):
    path: str = Field(max_length=500)  # Full path or URL to the image
    name: str = Field(max_length=255)  # Filename without extension
    item_id: uuid.UUID = Field(foreign_key="item.id", nullable=False, ondelete="CASCADE")
    display_order: int = Field(default=0)  # Position of the image within the item's gallery


# Properties to receive on image creation
class ImageCreate(ImageBase):
    pass


# Properties to receive on image update
class ImageUpdate(SQLModel):
    path: Optional[str] = Field(default=None, max_length=500)
    name: Optional[str] = Field(default=None, max_length=255)
    display_order: Optional[int] = Field(default=None)


# Database model, database table inferred from class name
class ItemImage(ImageBase, table=True):  # type: ignore[call-arg]
    __tablename__ = "image"  # Keep existing table name for backward compatibility
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    created_at: datetime = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime, nullable=False)
    )
    item: Optional["Item"] = Relationship(back_populates="item_images")


# Properties to return via API, id is always required
class ImagePublic(ImageBase):
    id: uuid.UUID
    created_at: datetime


class ImagesPublic(SQLModel):
    data: list[ImagePublic]
    count: int


# Email Log for tracking email sends
class EmailLogBase(SQLModel):
    email_to: str = Field(max_length=255)
    email_type: str = Field(max_length=50)  # e.g., "welcome", "confirmation", "password_reset"
    subject: str = Field(max_length=255)
    status: str = Field(max_length=20)  # "pending", "sent", "failed"
    error_message: Optional[str] = Field(default=None, max_length=1000)


# Database model
class EmailLog(EmailLogBase, table=True):  # type: ignore[call-arg]
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: Optional[uuid.UUID] = Field(default=None, foreign_key="user.id")
    created_at: datetime = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime, nullable=False)
    )
    sent_at: Optional[datetime] = Field(
        default=None,
        sa_column=Column(DateTime, nullable=True)
    )


# Properties to return via API
class EmailLogPublic(EmailLogBase):
    id: uuid.UUID
    user_id: Optional[uuid.UUID]
    created_at: datetime
    sent_at: Optional[datetime]


# Contact form enquiries
class ContactEnquiryBase(SQLModel):
    name: str = Field(max_length=255)
    email: EmailStr = Field(max_length=255)
    subject: Optional[str] = Field(default=None, max_length=255)
    message: str = Field(max_length=5000)


# Properties to receive via API from the public contact form
class ContactEnquiryCreate(ContactEnquiryBase):
    # Honeypot field: real users never see it, bots fill it in
    website: Optional[str] = Field(default=None, max_length=255)


# Database model
class ContactEnquiry(ContactEnquiryBase, table=True):  # type: ignore[call-arg]
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    status: str = Field(default="new", max_length=20)
    created_at: datetime = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime, nullable=False)
    )


# Properties to return via API
class ContactEnquiryPublic(ContactEnquiryBase):
    id: uuid.UUID
    status: str
    created_at: datetime


class ContactEnquiriesPublic(SQLModel):
    data: list[ContactEnquiryPublic]
    count: int


# AI analysis of contact enquiries (superuser-reviewed before any reply is sent)
class EnquiryAnalysisBase(SQLModel):
    status: str = Field(default="pending", max_length=20)
    extraction: Optional[dict[str, Any]] = Field(
        default=None, sa_column=Column(JSON, nullable=True)
    )
    draft_subject: Optional[str] = Field(default=None, max_length=500)
    draft_body: Optional[str] = Field(default=None, sa_column=Column(String, nullable=True))
    prompt_version: Optional[int] = None
    model: Optional[str] = Field(default=None, max_length=100)
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    cost_usd: Optional[float] = None
    latency_ms: Optional[int] = None
    error: Optional[str] = Field(default=None, sa_column=Column(String, nullable=True))


class EnquiryAnalysis(EnquiryAnalysisBase, table=True):  # type: ignore[call-arg]
    __tablename__ = "enquiry_analysis"
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    enquiry_id: uuid.UUID = Field(
        foreign_key="contactenquiry.id", unique=True, index=True
    )
    reviewed_by: Optional[uuid.UUID] = Field(default=None, foreign_key="user.id")
    reviewed_at: Optional[datetime] = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    sent_at: Optional[datetime] = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    created_at: datetime = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime, nullable=False)
    )
    updated_at: datetime = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime, nullable=False)
    )


class EnquiryAnalysisPublic(EnquiryAnalysisBase):
    id: uuid.UUID
    enquiry_id: uuid.UUID
    reviewed_by: Optional[uuid.UUID]
    reviewed_at: Optional[datetime]
    sent_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime


class EnquiryAdminPublic(ContactEnquiryPublic):
    analysis_status: Optional[str] = None
    missing_information_count: int = 0


class EnquiriesAdminPublic(SQLModel):
    data: list[EnquiryAdminPublic]
    count: int


class EnquiryAnalysesPublic(SQLModel):
    data: list[EnquiryAnalysisPublic]
    count: int


class EnquiryAnalysisUpdate(SQLModel):
    """Reviewer edits to extraction fields and/or the draft reply."""
    extraction: Optional[dict[str, Any]] = None
    draft_subject: Optional[str] = Field(default=None, max_length=500)
    draft_body: Optional[str] = None
    status: Optional[Literal["pending", "completed", "failed", "sent", "dismissed"]] = None


class EnquiryRespond(SQLModel):
    subject: str = Field(min_length=1, max_length=500)
    body: str = Field(min_length=1)


# Shared properties for NFC tags (NTAG 424 DNA)
# NOTE: No key material is ever stored in the database. Per-tag keys are
# derived from a master key (NFC_MASTER_KEY env var) via AES-CMAC
# diversification using the tag UID.
class NfcTagStatus(str, Enum):
    ACTIVE = "active"
    REVOKED = "revoked"


class NfcTagBase(SQLModel):
    uid: str = Field(min_length=14, max_length=14, regex=r"^[0-9A-Fa-f]{14}$")  # 7-byte UID as hex
    item_id: uuid.UUID = Field(foreign_key="item.id", nullable=False)


# Properties to receive on tag registration
class NfcTagCreate(NfcTagBase):
    pass


# Database model
class NfcTag(NfcTagBase, table=True):  # type: ignore[call-arg]
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    uid: str = Field(min_length=14, max_length=14, unique=True, index=True)
    last_read_counter: Optional[int] = Field(default=None)  # None = never tapped
    status: NfcTagStatus = Field(
        default=NfcTagStatus.ACTIVE,
        sa_column=Column(String(length=20), nullable=False),
    )
    created_at: datetime = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime, nullable=False)
    )


# Properties to return via API
class NfcTagPublic(NfcTagBase):
    id: uuid.UUID
    last_read_counter: Optional[int]
    status: NfcTagStatus
    created_at: datetime


class NfcTagsPublic(SQLModel):
    data: list[NfcTagPublic]
    count: int


# Relation kinds between todos. Most come in inverse pairs; the link stores
# the relation from the `from_id` todo's perspective, and the inverse is
# used when reading from the `to_id` todo's perspective.
class TodoRelationType(str, Enum):
    DEPENDS_ON = "depends_on"
    REQUIRED_BY = "required_by"
    BLOCKING = "blocking"
    BLOCKED_BY = "blocked_by"
    PARENT = "parent"
    CHILD = "child"
    LINKED = "linked"


TODO_RELATION_INVERSE: dict[TodoRelationType, TodoRelationType] = {
    TodoRelationType.DEPENDS_ON: TodoRelationType.REQUIRED_BY,
    TodoRelationType.REQUIRED_BY: TodoRelationType.DEPENDS_ON,
    TodoRelationType.BLOCKING: TodoRelationType.BLOCKED_BY,
    TodoRelationType.BLOCKED_BY: TodoRelationType.BLOCKING,
    TodoRelationType.PARENT: TodoRelationType.CHILD,
    TodoRelationType.CHILD: TodoRelationType.PARENT,
    TodoRelationType.LINKED: TodoRelationType.LINKED,
}


# Link table for directed relations between todos
class TodoLink(SQLModel, table=True):  # type: ignore[call-arg]
    from_id: uuid.UUID = Field(foreign_key="todo.id", primary_key=True)
    to_id: uuid.UUID = Field(foreign_key="todo.id", primary_key=True)
    relation: TodoRelationType = Field(
        default=TodoRelationType.LINKED,
        sa_column=Column(String(length=20), nullable=False),
    )


# A directed relation to another todo, used in API payloads
class TodoRelation(SQLModel):
    id: uuid.UUID
    relation: TodoRelationType = TodoRelationType.LINKED


# Shared properties for Todo
class TodoBase(SQLModel):
    title: str = Field(min_length=1, max_length=255)
    description: Optional[str] = Field(default=None, max_length=2000)
    deadline: Optional[datetime] = Field(
        default=None, sa_column=Column(DateTime, nullable=True)
    )
    position: int = Field(default=0, index=True)


# Properties to receive on todo creation
class TodoCreate(SQLModel):
    title: str = Field(min_length=1, max_length=255)
    description: Optional[str] = Field(default=None, max_length=2000)
    deadline: Optional[datetime] = None
    related: list[TodoRelation] = []


# Properties to receive on todo update, all are optional
class TodoUpdate(SQLModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    description: Optional[str] = Field(default=None, max_length=2000)
    deadline: Optional[datetime] = None
    related: Optional[list[TodoRelation]] = None


# Payload for drag-and-drop reordering
class TodoReorder(SQLModel):
    ordered_ids: list[uuid.UUID]


# Database model, database table inferred from class name
class Todo(TodoBase, table=True):  # type: ignore[call-arg]
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)


# Properties to return via API, id is always required
class TodoPublic(TodoBase):
    id: uuid.UUID
    related: list[TodoRelation] = []

    @classmethod
    def from_todo(cls, todo: "Todo", related: list[TodoRelation]) -> "TodoPublic":
        return cls(
            id=todo.id,
            title=todo.title,
            description=todo.description,
            deadline=todo.deadline,
            position=todo.position,
            related=sorted(related, key=lambda r: str(r.id)),
        )


class TodosPublic(SQLModel):
    data: list[TodoPublic]
    count: int


# Filament inventory (3D printing materials), superuser-managed
_COLOUR_HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _validate_colour_hex(v: Optional[str]) -> Optional[str]:
    if v is not None and not _COLOUR_HEX_RE.match(v):
        raise ValueError("colour_hex must be a hex colour like #1E3A8A")
    return v


class FilamentBase(SQLModel):
    colour: str = Field(min_length=1, max_length=100)
    colour_hex: Optional[str] = Field(default=None, max_length=7)
    available_for_stools: bool = False
    material: FilamentMaterial = Field(default=FilamentMaterial.PLA)
    spools: float = Field(default=0.0, ge=0)  # Number of (possibly partial) spools in stock
    refills: float = Field(default=0.0, ge=0)  # Local refills (no spool), supplier colours only
    manufacturer: str = Field(min_length=1, max_length=255)
    price: Optional[float] = Field(default=None, ge=0)  # Price per spool in EUR
    purchase_url: Optional[str] = Field(default=None, max_length=500)

    @field_validator("colour_hex")
    @classmethod
    def validate_colour_hex(cls, v: Optional[str]) -> Optional[str]:
        return _validate_colour_hex(v)


# Properties to receive on filament creation
class FilamentCreate(FilamentBase):
    pass


# Properties to receive on filament update, all are optional
class FilamentUpdate(SQLModel):
    colour: Optional[str] = Field(default=None, min_length=1, max_length=100)
    colour_hex: Optional[str] = Field(default=None, max_length=7)
    available_for_stools: Optional[bool] = None
    material: Optional[FilamentMaterial] = Field(default=None)
    spools: Optional[float] = Field(default=None, ge=0)
    refills: Optional[float] = Field(default=None, ge=0)
    manufacturer: Optional[str] = Field(default=None, min_length=1, max_length=255)
    price: Optional[float] = Field(default=None, ge=0)
    purchase_url: Optional[str] = Field(default=None, max_length=500)

    @field_validator("colour_hex")
    @classmethod
    def validate_colour_hex(cls, v: Optional[str]) -> Optional[str]:
        return _validate_colour_hex(v)


class FilamentSupplierVariant(SQLModel):
    """One purchasable option (refill or with spool) of a supplier colour."""
    sku: str
    name: str
    price: float
    availability: str
    purchase_url: str


class FilamentSupplierVariants(SQLModel):
    spool: Optional[FilamentSupplierVariant] = None
    refill: Optional[FilamentSupplierVariant] = None


class FilamentSupplier(SQLModel):
    product_name: Optional[str] = Field(default=None, max_length=100)
    # Supplier colour number, e.g. "30403"; one row per product colour.
    supplier_colour_code: Optional[str] = Field(default=None, max_length=20)
    supplier_checked_at: Optional[datetime] = Field(
        default=None, sa_column=Column(DateTime(timezone=True), nullable=True)
    )
    supplier_data: Optional[dict[str, Any]] = Field(
        default=None, sa_column=Column(JSON, nullable=True)
    )


# Supplier fields are read-only through the manual create/update APIs.
class Filament(FilamentBase, FilamentSupplier, table=True):  # type: ignore[call-arg]
    __table_args__ = (
        UniqueConstraint(
            "product_name", "supplier_colour_code", name="uq_filament_supplier_colour"
        ),
    )
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    supplier_variants: Optional[dict[str, Any]] = Field(
        default=None, sa_column=Column(JSON, nullable=True)
    )
    material: FilamentMaterial = Field(
        default=FilamentMaterial.PLA,
        sa_column=Column(String(length=20), nullable=False),
    )
    created_at: datetime = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime, nullable=False)
    )


# Properties to return via API, id is always required
class FilamentPublic(FilamentBase, FilamentSupplier):
    id: uuid.UUID
    created_at: datetime
    supplier_variants: Optional[FilamentSupplierVariants] = None


class FilamentsPublic(SQLModel):
    data: list[FilamentPublic]
    count: int


class StoolColourPublic(SQLModel):
    id: uuid.UUID
    colour: str
    colour_hex: str
    material: FilamentMaterial
    manufacturer: str


class MaterialColourPublic(SQLModel):
    """A colour available for a product, with current availability."""
    product: str
    colour: str
    colour_hex: str
    availability: Literal["ubdm", "eu", "unavailable"]


class FilamentImportRequest(SQLModel):
    product: BambuProductKey = "petg-basic"


class FilamentImportResult(SQLModel):
    imported: int
    checked_at: datetime
    hex_updated: int = 0
    hex_error: Optional[str] = None
    product_name: Optional[str] = None


class FilamentStockAdjustment(SQLModel):
    delta: float = Field(ge=-1000, le=1000)
    variant: Literal["spool", "refill"] = "spool"


# ---------------------------------------------------------------------------
# Item colour picker: click-guided colour zones for customer recolouring
# ---------------------------------------------------------------------------


class ColourZonePublic(SQLModel):
    """One recolourable zone of a product image."""
    id: str
    label: str
    mask_url: str
    product: Optional[str] = None


class ItemColourPicker(SQLModel, table=True):  # type: ignore[call-arg]
    __tablename__ = "itemcolourpicker"
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    item_id: uuid.UUID = Field(
        foreign_key="item.id", nullable=False, unique=True, ondelete="CASCADE"
    )
    source_path: str = Field(max_length=500)  # URL of the normalized source image
    width: int
    height: int
    zones: list[dict[str, Any]] = Field(
        default_factory=list, sa_column=Column(JSON)
    )  # [{id, label, mask_url}]
    recipe: dict[str, Any] = Field(
        default_factory=dict, sa_column=Column(JSON)
    )  # samples/tolerances so the editor can re-edit
    created_at: datetime = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime, nullable=False)
    )
    updated_at: datetime = Field(
        default_factory=datetime.utcnow,
        sa_column=Column(DateTime, nullable=False)
    )


class ItemColourPickerPublic(SQLModel):
    item_id: uuid.UUID
    source_url: str
    width: int
    height: int
    zones: list[ColourZonePublic]
    recipe: dict[str, Any]
    updated_at: datetime


class ColourZoneCoverage(SQLModel):
    coverage: dict[str, float]
    unassigned_fraction: float
