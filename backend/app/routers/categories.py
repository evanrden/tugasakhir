from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.models import Category, Product
from app.schemas.schemas import CategoryCreate, CategoryOut, CategoryUpdate

router = APIRouter(prefix="/categories", tags=["Categories"])


@router.get("/", response_model=List[CategoryOut])
def list_categories(db: Session = Depends(get_db)):
    return db.query(Category).all()


@router.post("/", response_model=CategoryOut, status_code=201)
def create_category(payload: CategoryCreate, db: Session = Depends(get_db)):
    if db.query(Category).filter(Category.name == payload.name).first():
        raise HTTPException(status_code=409, detail="Category name already exists")
    cat = Category(**payload.model_dump())
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


@router.patch("/{cat_id}", response_model=CategoryOut)
def update_category(cat_id: str, payload: CategoryUpdate, db: Session = Depends(get_db)):
    cat = db.query(Category).filter(Category.id == cat_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    # Hanya update field yang dikirim (exclude_unset) supaya user bisa
    # patch sebagian saja, misal hanya description tanpa name.
    data = payload.model_dump(exclude_unset=True)
    if "name" in data and data["name"] != cat.name:
        if db.query(Category).filter(Category.name == data["name"]).first():
            raise HTTPException(status_code=409, detail="Category name already exists")
    for k, v in data.items():
        setattr(cat, k, v)
    db.commit()
    db.refresh(cat)
    return cat


@router.delete("/{cat_id}", status_code=204)
def delete_category(cat_id: str, db: Session = Depends(get_db)):
    cat = db.query(Category).filter(Category.id == cat_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    if db.query(Product).filter(Product.category_id == cat_id).first():
        raise HTTPException(status_code=409, detail="Kategori masih memiliki produk, hapus produk terlebih dahulu")
    db.delete(cat)
    db.commit()


@router.get("/{cat_id}/stats")
def category_stats(cat_id: str, db: Session = Depends(get_db)):
    cat = db.query(Category).filter(Category.id == cat_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")

    products = db.query(Product).filter(Product.category_id == cat_id).all()
    total_stock_value: float = 0.0
    for p in products:
        total_stock_value += float(p.unit_price) * int(p.current_stock)  # type: ignore[arg-type]

    abc_dist: dict[str, int] = {"A": 0, "B": 0, "C": 0, "Unclassified": 0}
    for p in products:
        key = p.abc_category.value if p.abc_category else "Unclassified"
        abc_dist[key] = abc_dist.get(key, 0) + 1

    return {
        "category_id": cat.id,
        "category_name": cat.name,
        "total_products": len(products),
        "total_stock_value": round(total_stock_value, 2),
        "abc_distribution": abc_dist,
    }
