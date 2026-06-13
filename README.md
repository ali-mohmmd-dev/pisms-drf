# PISMS - Product Inventory & Stock Management System (DRF Backend)

PISMS is a robust and scalable REST API built with **Django REST Framework (DRF)** and **PostgreSQL** to manage multi-variant product inventories and real-time stock levels. It automates sub-variant (SKU/combination) generation via cartesian products and ensures stock transactional integrity using database locking.

---

## 🚀 Features

- **Product & Variant Catalog**: Manage products with custom variants (e.g., *Size*, *Color*) and options (e.g., *S, M, L*, *Red, Blue*).
- **Auto-Generated Sub-Variants**: Automatically calculates and creates all unique combination SKUs (e.g., `Shirt / S / Red`) upon product creation or variant addition.
- **Stock Management with Transactional Integrity**:
  - **Purchase Transactions**: Increases stock levels.
  - **Sale Transactions**: Decreases stock levels with validation guarding against negative stock.
  - **Atomic Updates**: Uses Django's `F()` expressions and `select_for_update()` database locks to prevent race conditions during concurrent stock updates.
  - **Total Stock Rollup**: Automatically keeps the parent product's `TotalStock` in sync.
- **Low Stock Alerts**: Configurable stock threshold alerts (`low_stock_threshold` and `is_low_stock` status).
- **Audit Trails**: Detailed stock report listing transactions with filters for date range, product, transaction type, and user attribution.
- **Auto-Generated OpenAPI & Swagger Docs**: Fully interactive API documentation powered by `drf-spectacular`.

---

## 🛠️ Tech Stack

- **Framework**: Django 6.0.6 & Django REST Framework 3.17.1
- **Database**: PostgreSQL (recommended) / SQLite (fallback)
- **API Documentation**: OpenAPI 3.0 via `drf-spectacular`
- **Other Key Packages**: `django-filter`, `django-cors-headers`, `versatileimagefield`, `pillow`, `psycopg2-binary`

---

## 📋 Data Model Overview

Below is the database architecture showing how products, variants, sub-variants, and stock transactions relate to one another.

```mermaid
erDiagram
    Products ||--o{ ProductVariant : "has"
    Products ||--o{ SubVariant : "generates"
    ProductVariant ||--|{ VariantOption : "defines"
    SubVariant }|--|{ VariantOption : "composed of"
    SubVariant ||--o{ StockTransaction : "logs"
    
    Products {
        uuid id PK
        bigint ProductID UNIQUE
        varchar ProductCode UNIQUE
        varchar ProductName
        image ProductImage
        decimal TotalStock
        boolean IsFavourite
        boolean Active
        datetime CreatedDate
    }

    ProductVariant {
        uuid id PK
        uuid product FK
        varchar name "e.g., Size"
    }

    VariantOption {
        uuid id PK
        uuid variant FK
        varchar value "e.g., S"
    }

    SubVariant {
        uuid id PK
        uuid product FK
        varchar combination_label "e.g., S / Red"
        decimal current_stock
        decimal low_stock_threshold
    }

    StockTransaction {
        uuid id PK
        uuid sub_variant FK
        varchar transaction_type "PURCHASE / SALE"
        decimal quantity
        text notes
        uuid created_by FK
        datetime created_at
    }
```

---

## ⚙️ Getting Started

### Prerequisites

- Python 3.10 or higher
- PostgreSQL Database (locally installed or Dockerized)

### Installation & Setup

1. **Clone the Repository**
   ```bash
   git clone https://github.com/ali-mohmmd-dev/pisms-drf.git
   cd pisms-drf
   ```

2. **Set up Virtual Environment**
   ```bash
   python -m venv .venv
   # On Windows:
   .venv\Scripts\activate
   # On macOS/Linux:
   source .venv/bin/activate
   ```

3. **Install Dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Environment Variables**
   Create a `.env` file in the root directory. You can copy the template from `.env.example`:
   ```bash
   cp .env.example .env
   ```
   Configure the database credentials and the Django `SECRET_KEY` inside `.env`.

5. **Run Migrations**
   ```bash
   python manage.py migrate
   ```

6. **Create a Superuser** (for Django Admin access)
   ```bash
   python manage.py createsuperuser
   ```

7. **Run the Development Server**
   ```bash
   python manage.py runserver
   ```
   The backend will start at `http://127.0.0.1:8000/`.

---

## 🔌 API Endpoints Reference

### Interactive API Documentation

- **Swagger UI**: [http://127.0.0.1:8000/api/docs/](http://127.0.0.1:8000/api/docs/)
- **ReDoc**: [http://127.0.0.1:8000/api/docs/redoc/](http://127.0.0.1:8000/api/docs/redoc/)
- **Raw OpenAPI Schema**: `http://127.0.0.1:8000/api/schema/`

### Inventory Endpoints

| HTTP Method | Endpoint | Description |
| :--- | :--- | :--- |
| **GET** | `/api/products/` | List all active products (supports `?search=` query parameter). |
| **POST** | `/api/products/` | Create a product along with its variants and options. Automatically generates sub-variant combinations. |
| **GET** | `/api/products/{id}/` | Get product details including all variants, option values, and current sub-variants. |
| **PUT** | `/api/products/{id}/` | Update basic product fields (name, code, HSN code, favorite status). |
| **DELETE**| `/api/products/{id}/` | Soft delete product (sets `Active=False`). |
| **GET** | `/api/products/{product_id}/variants/` | List all variants (e.g., Size, Color) and options for a product. |
| **POST** | `/api/products/{product_id}/variants/` | Add a new variant type and options. Regenerates all sub-variants combination labels. |
| **PUT** | `/api/variants/{id}/` | Update a variant's metadata. |
| **DELETE**| `/api/variants/{id}/` | Delete a variant type. Triggers cleanup and sub-variant label regeneration. |
| **GET** | `/api/products/{product_id}/subvariants/` | List all calculated sub-variants for a specific product. |

### Stock Management Endpoints

| HTTP Method | Endpoint | Description |
| :--- | :--- | :--- |
| **GET** | `/api/stock/` | Get current stock levels of all sub-variants. Supports `?product_id=` filter. |
| **POST** | `/api/stock/purchase/`| Log a Purchase transaction. Increments sub-variant stock and product total stock. |
| **POST** | `/api/stock/sale/` | Log a Sale transaction. Decrements stock level. Fails if requested quantity > current stock. |
| **GET** | `/api/stock/report/` | Comprehensive stock transaction ledger. Supports paging and filters: `start_date`, `end_date`, `product_id`, `transaction_type`. |

---

## 🔒 Security & Performance

- **Authentication**: Supports session-based and token-based authentication (extensible to JWT).
- **CORS Configuration**: Set up specifically for integration with modern frontends (e.g., Vite/React) using `django-cors-headers`.
- **Database Locks**: Employs `select_for_update()` inside database transaction blocks (`transaction.atomic`) when modifying stock counts to prevent double-spending or race condition inaccuracies.
