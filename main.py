import os
import secrets

from fastapi import FastAPI, Request, Depends, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.security import OAuth2PasswordRequestForm

from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from database import Base, engine, SessionLocal, get_db

from models import (
    User,
    Category,
    Service,
    CartItem,
    Order,
    OrderItem,
    TrackingHistory
)

from schemas import (
    UserCreate,
    CategoryCreate,
    ServiceCreate,
    ServiceRead,
    CartCreate,
    OrderCreate,
    StatusUpdate
)

from auth import (
    hash_password,
    verify_password,
    create_access_token,
    get_current_user,
    get_admin
)

# ==========================================
# ДЕРЕКҚОР ЖӘНЕ FASTAPI
# ==========================================

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Qanat Courier",
    description="Курьерлік жеткізілімдерді қадағалау жүйесі",
    version="1.0.0"
)

app.mount(
    "/static",
    StaticFiles(directory="static"),
    name="static"
)

templates = Jinja2Templates(directory="templates")

# ==========================================
# ЖЕТКІЗІЛІМ МӘРТЕБЕЛЕРІ
# ==========================================

STATUSES = [
    "Қабылданды",
    "Сұрыптау орталығында",
    "Жолда",
    "Курьерге берілді",
    "Жеткізілді"
]

# ==========================================
# БАСТАПҚЫ ҚЫЗМЕТТЕР
# ==========================================

def seed_services():

    with SessionLocal() as db:

        if db.query(Category).count() == 0:

            category = Category(
                name="Курьерлік жеткізу"
            )

            db.add(category)
            db.flush()

            services = [

                Service(
                    name="Стандарт жеткізу",
                    description="Қала ішінде жеткізу",
                    price=1500,
                    category_id=category.id
                ),

                Service(
                    name="Экспресс жеткізу",
                    description="Шұғыл жеткізу",
                    price=3000,
                    category_id=category.id
                ),

                Service(
                    name="Жүк тасымалдау",
                    description="Үлкен жүктерді жеткізу",
                    price=5000,
                    category_id=category.id
                ),

                Service(
                    name="Қалааралық жеткізу",
                    description="Қазақстан бойынша жеткізу",
                    price=4000,
                    category_id=category.id
                )

            ]

            db.add_all(services)
            db.commit()

seed_services()
# ==========================================
# ОНЛАЙН ӘКІМШІ АККАУНТЫН ЖАСАУ
# ==========================================

def seed_admin():
    password = os.getenv("ADMIN_PASSWORD")

    if not password:
        return

    if len(password) < 12 or len(password.encode()) > 72:
        raise RuntimeError("Invalid admin password length")

    with SessionLocal() as db:

        admin = db.query(User).filter(
            User.email == "admin@qanat.kz"
        ).first()

        if admin is None:
            admin = User(
                name="Administrator",
                email="admin@qanat.kz",
                password=hash_password(password),
                role="admin"
            )

            db.add(admin)

        elif admin.role != "admin":
            raise RuntimeError("Admin email is already occupied")

        elif not verify_password(password, admin.password):
            admin.password = hash_password(password)

        db.commit()


seed_admin()

# ==========================================
# БАСТЫ БЕТ
# ==========================================


@app.get("/")
def home(
    request: Request,
    tracking: str = "",
    db: Session = Depends(get_db)
):
    tracking = tracking.strip()

    order = None

    if tracking:
        order = db.query(Order).filter(
            Order.tracking_number == tracking
        ).first()

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "tracking": tracking,
            "order": order
        }
    )



@app.post("/register")
def register(
    data: UserCreate,
    db: Session = Depends(get_db)
):

    email = data.email.strip().lower()

    existing = db.query(User).filter(
        User.email == email
    ).first()

    if existing:

        raise HTTPException(
            status_code=409,
            detail="Бұл email бұрын тіркелген"
        )

    user = User(
        name=data.name.strip(),
        email=email,
        password=hash_password(data.password),
        role="customer"
    )

    db.add(user)
    db.commit()

    return {
        "message": "Тіркелу сәтті аяқталды"
    }

# ==========================================
# АВТОРИЗАЦИЯ
# ==========================================

@app.post("/token")
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):

    email = form_data.username.strip().lower()

    user = db.query(User).filter(
        User.email == email
    ).first()

    if not user or not verify_password(
        form_data.password,
        user.password
    ):

        raise HTTPException(
            status_code=401,
            detail="Email немесе құпиясөз қате",
            headers={"WWW-Authenticate": "Bearer"}
        )

    token = create_access_token(user.id)

    return {
        "access_token": token,
        "token_type": "bearer"
    }

# ==========================================
# ПАЙДАЛАНУШЫ ПРОФИЛІ
# ==========================================

@app.get("/me")
def profile(
    user: User = Depends(get_current_user)
):

    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role
    }

# ==========================================
# ҚЫЗМЕТТЕР ТІЗІМІ
# ==========================================

@app.get("/services", response_model=list[ServiceRead])
def get_services(
    db: Session = Depends(get_db)
):

    return db.query(Service).order_by(
        Service.id
    ).all()

# ==========================================
# ҚЫЗМЕТТІҢ ТОЛЫҚ МӘЛІМЕТІ
# ==========================================

@app.get(
    "/services/{service_id}",
    response_model=ServiceRead
)
def service_detail(
    service_id: int,
    db: Session = Depends(get_db)
):

    service = db.get(Service, service_id)

    if not service:

        raise HTTPException(
            404,
            "Қызмет табылмады"
        )

    return service

# ==========================================
# САНАТТАР ТІЗІМІ
# ==========================================

@app.get("/categories")
def get_categories(
    db: Session = Depends(get_db)
):

    return db.query(Category).order_by(
        Category.id
    ).all()

# ==========================================
# КАТАЛОГ, ІЗДЕУ, СҮЗГІЛЕУ, ПАГИНАЦИЯ
# ==========================================

@app.get("/catalog")
def catalog(
    search: str = "",
    category_id: int = Query(0, ge=0),
    min_price: int = Query(0, ge=0),
    max_price: int = Query(1000000, ge=0),
    page: int = Query(1, ge=1),
    limit: int = Query(4, ge=1, le=100),
    db: Session = Depends(get_db)
):

    query = db.query(Service)

    query = query.filter(
        Service.price >= min_price,
        Service.price <= max_price
    )

    if category_id:

        query = query.filter(
            Service.category_id == category_id
        )

    services = query.order_by(Service.id).all()

    if search.strip():

        services = [
            service for service in services
            if search.strip().casefold()
            in service.name.casefold()
        ]

    total = len(services)

    start = (page - 1) * limit

    return {
        "items": services[start:start + limit],
        "total": total,
        "page": page,
        "pages": (total + limit - 1) // limit
    }

# ==========================================
# СЕБЕТКЕ ҚЫЗМЕТ ҚОСУ
# ==========================================

@app.post("/cart")
def add_to_cart(
    data: CartCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    service = db.get(Service, data.service_id)

    if not service:

        raise HTTPException(
            404,
            "Қызмет табылмады"
        )

    item = db.query(CartItem).filter(
        CartItem.user_id == user.id,
        CartItem.service_id == data.service_id
    ).first()

    if item:

        if item.quantity + data.quantity > 100:

            raise HTTPException(
                422,
                "Қызмет саны 100-ден аспауы керек"
            )

        item.quantity += data.quantity

    else:

        item = CartItem(
            user_id=user.id,
            service_id=data.service_id,
            quantity=data.quantity
        )

        db.add(item)

    db.commit()

    return {
        "message": "Қызмет себетке қосылды"
    }

# ==========================================
# СЕБЕТТІ КӨРУ
# ==========================================

@app.get("/cart")
def view_cart(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    items = db.query(CartItem).filter(
        CartItem.user_id == user.id
    ).all()

    result = []

    total = 0

    for item in items:

        service = db.get(
            Service,
            item.service_id
        )

        if not service:
            continue

        price = service.price * item.quantity

        total += price

        result.append({
            "id": item.id,
            "service_id": service.id,
            "service": service.name,
            "quantity": item.quantity,
            "price": price
        })

    return {
        "items": result,
        "total": total
    }

# ==========================================
# СЕБЕТТЕГІ САНДЫ ӨЗГЕРТУ
# ==========================================

class QuantityUpdate(BaseModel):

    quantity: int = Field(ge=1, le=100)

@app.put("/cart/{item_id}")
def update_cart(
    item_id: int,
    data: QuantityUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    item = db.query(CartItem).filter(
        CartItem.id == item_id,
        CartItem.user_id == user.id
    ).first()

    if not item:

        raise HTTPException(
            404,
            "Қызмет табылмады"
        )

    item.quantity = data.quantity

    db.commit()

    return {
        "message": "Қызмет саны өзгертілді"
    }

# ==========================================
# СЕБЕТТЕН ҚЫЗМЕТТІ ЖОЮ
# ==========================================

@app.delete("/cart/{item_id}")
def remove_from_cart(
    item_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    item = db.query(CartItem).filter(
        CartItem.id == item_id,
        CartItem.user_id == user.id
    ).first()

    if not item:

        raise HTTPException(
            404,
            "Қызмет табылмады"
        )

    db.delete(item)
    db.commit()

    return {
        "message": "Қызмет себеттен жойылды"
    }

# ==========================================
# ТАПСЫРЫС РӘСІМДЕУ
# ==========================================

@app.post("/orders")
def create_order(
    data: OrderCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    items = db.query(CartItem).filter(
        CartItem.user_id == user.id
    ).all()

    if not items:

        raise HTTPException(
            400,
            "Себет бос"
        )

    total = 0
    selected_services = []

    for item in items:

        service = db.get(
            Service,
            item.service_id
        )

        if not service:

            raise HTTPException(
                409,
                "Себеттегі қызмет қолжетімсіз"
            )

        total += service.price * item.quantity

        selected_services.append(
            (item, service)
        )

    tracking_number = (
        "QC" + secrets.token_hex(6).upper()
    )

    while db.query(Order).filter(
        Order.tracking_number == tracking_number
    ).first():

        tracking_number = (
            "QC" + secrets.token_hex(6).upper()
        )

    order = Order(
        user_id=user.id,
        tracking_number=tracking_number,
        sender=data.sender,
        receiver=data.receiver,
        phone=data.phone,
        from_address=data.from_address,
        to_address=data.to_address,
        status="Қабылданды",
        total_price=total
    )

    db.add(order)
    db.flush()

    for item, service in selected_services:

        order_item = OrderItem(
            order_id=order.id,
            service_id=service.id,
            quantity=item.quantity,
            price=service.price
        )

        db.add(order_item)

        db.delete(item)

    history = TrackingHistory(
        order_id=order.id,
        status="Қабылданды",
        location=data.from_address
    )

    db.add(history)

    db.commit()

    return {
        "message": "Тапсырыс қабылданды",
        "tracking_number": tracking_number,
        "total_price": total,
        "status": "Қабылданды"
    }

# ==========================================
# ПАЙДАЛАНУШЫНЫҢ ТАПСЫРЫСТАРЫ
# ==========================================

@app.get("/orders")
def my_orders(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    return db.query(Order).filter(
        Order.user_id == user.id
    ).order_by(
        Order.id.desc()
    ).all()

# ==========================================
# ЖЕТКІЗІЛІМДІ ҚАДАҒАЛАУ ТАРИХЫ
# ==========================================

@app.get("/tracking/{tracking_number}")
def tracking_history(
    tracking_number: str,
    db: Session = Depends(get_db)
):

    order = db.query(Order).filter(
        Order.tracking_number == tracking_number.strip()
    ).first()

    if not order:

        raise HTTPException(
            404,
            "Сәлемдеме табылмады"
        )

    history = db.query(TrackingHistory).filter(
        TrackingHistory.order_id == order.id
    ).order_by(
        TrackingHistory.created_at,
        TrackingHistory.id
    ).all()

    return {

        "tracking_number": order.tracking_number,

        "status": order.status,

        "history": [

            {
                "status": item.status,
                "location": item.location,
                "date": item.created_at.strftime(
                    "%d.%m.%Y %H:%M"
                )
            }

            for item in history

        ]
    }

# ==========================================
# ӘКІМШІ: БАРЛЫҚ ТАПСЫРЫСТАР
# ==========================================

@app.get("/admin/orders")
def admin_orders(
    admin: User = Depends(get_admin),
    db: Session = Depends(get_db)
):

    return db.query(Order).order_by(
        Order.id.desc()
    ).all()

# ==========================================
# ӘКІМШІ: МӘРТЕБЕНІ ӨЗГЕРТУ
# ==========================================

@app.put("/admin/orders/{tracking_number}")
def update_status(
    tracking_number: str,
    data: StatusUpdate,
    admin: User = Depends(get_admin),
    db: Session = Depends(get_db)
):

    order = db.query(Order).filter(
        Order.tracking_number == tracking_number.strip()
    ).first()

    if not order:

        raise HTTPException(
            404,
            "Тапсырыс табылмады"
        )

    if data.status not in STATUSES:

        raise HTTPException(
            422,
            "Мәртебе дұрыс емес"
        )

    if order.status not in STATUSES:

        raise HTTPException(
            409,
            "Ағымдағы мәртебе дұрыс емес"
        )

    current_index = STATUSES.index(
        order.status
    )

    next_index = STATUSES.index(
        data.status
    )

    if next_index != current_index + 1:

        raise HTTPException(
            400,
            "Мәртебені тек келесі кезеңге өзгертуге болады"
        )

    order.status = data.status

    history = TrackingHistory(
        order_id=order.id,
        status=data.status,
        location=data.location.strip()
    )

    db.add(history)
    db.commit()

    return {
        "message": "Мәртебе сәтті өзгертілді",
        "tracking_number": order.tracking_number,
        "status": order.status
    }

# ==========================================
# ӘКІМШІ: ЖАҢА ҚЫЗМЕТ ҚОСУ
# ==========================================

@app.post("/admin/services")
def create_service(
    data: ServiceCreate,
    admin: User = Depends(get_admin),
    db: Session = Depends(get_db)
):

    if not db.get(Category, data.category_id):

        raise HTTPException(
            404,
            "Санат табылмады"
        )

    service = Service(
        **data.model_dump()
    )

    db.add(service)
    db.commit()
    db.refresh(service)

    return {
        "message": "Жаңа қызмет қосылды",
        "id": service.id
    }

# ==========================================
# ӘКІМШІ: ҚЫЗМЕТТІ ӨЗГЕРТУ
# ==========================================

@app.put("/admin/services/{service_id}")
def update_service(
    service_id: int,
    data: ServiceCreate,
    admin: User = Depends(get_admin),
    db: Session = Depends(get_db)
):

    service = db.get(Service, service_id)

    if not service:

        raise HTTPException(
            404,
            "Қызмет табылмады"
        )

    if not db.get(Category, data.category_id):

        raise HTTPException(
            404,
            "Санат табылмады"
        )

    for key, value in data.model_dump().items():

        setattr(service, key, value)

    db.commit()

    return {
        "message": "Қызмет жаңартылды"
    }

# ==========================================
# ӘКІМШІ: ҚЫЗМЕТТІ ЖОЮ
# ==========================================

@app.delete("/admin/services/{service_id}")
def delete_service(
    service_id: int,
    admin: User = Depends(get_admin),
    db: Session = Depends(get_db)
):

    service = db.get(Service, service_id)

    if not service:

        raise HTTPException(
            404,
            "Қызмет табылмады"
        )

    used = db.query(OrderItem).filter(
        OrderItem.service_id == service_id
    ).first()

    if used:

        raise HTTPException(
            409,
            "Бұл қызмет тапсырыста қолданылған"
        )

    db.query(CartItem).filter(
        CartItem.service_id == service_id
    ).delete()

    db.delete(service)
    db.commit()

    return {
        "message": "Қызмет жойылды"
    }

# ==========================================
# ӘКІМШІ: САНАТ ҚОСУ
# ==========================================

@app.post("/admin/categories")
def create_category(
    data: CategoryCreate,
    admin: User = Depends(get_admin),
    db: Session = Depends(get_db)
):

    name = data.name.strip()

    if len(name) < 2:

        raise HTTPException(
            422,
            "Санат атауы тым қысқа"
        )

    existing = db.query(Category).filter(
        Category.name == name
    ).first()

    if existing:

        raise HTTPException(
            409,
            "Бұл санат бұрыннан бар"
        )

    category = Category(
        name=name
    )

    db.add(category)
    db.commit()
    db.refresh(category)

    return {
        "message": "Санат қосылды",
        "id": category.id
    }

# ==========================================
# ӘКІМШІ: САНАТТЫ ӨЗГЕРТУ
# ==========================================

@app.put("/admin/categories/{category_id}")
def update_category(
    category_id: int,
    data: CategoryCreate,
    admin: User = Depends(get_admin),
    db: Session = Depends(get_db)
):

    category = db.get(Category, category_id)

    if not category:

        raise HTTPException(
            404,
            "Санат табылмады"
        )

    name = data.name.strip()

    if len(name) < 2:

        raise HTTPException(
            422,
            "Санат атауы тым қысқа"
        )

    existing = db.query(Category).filter(
        Category.name == name,
        Category.id != category_id
    ).first()

    if existing:

        raise HTTPException(
            409,
            "Бұл санат бұрыннан бар"
        )

    category.name = name

    db.commit()

    return {
        "message": "Санат өзгертілді"
    }

# ==========================================
# ӘКІМШІ: САНАТТЫ ЖОЮ
# ==========================================

@app.delete("/admin/categories/{category_id}")
def delete_category(
    category_id: int,
    admin: User = Depends(get_admin),
    db: Session = Depends(get_db)
):

    category = db.get(Category, category_id)

    if not category:

        raise HTTPException(
            404,
            "Санат табылмады"
        )

    used = db.query(Service).filter(
        Service.category_id == category_id
    ).first()

    if used:

        raise HTTPException(
            409,
            "Бұл санатта қызметтер бар"
        )

    db.delete(category)
    db.commit()

    return {
        "message": "Санат жойылды"
    }