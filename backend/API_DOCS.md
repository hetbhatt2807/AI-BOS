# 📘 KVSP Pharmacy API Documentation

## 🔐 Authentication

### POST /auth/register

Register a new user

Request:
{
"username": "kvsp",
"password": "1234",
"role": "admin"
}

Response:
{
"message": "User registered successfully"
}

---

### POST /auth/login

Login and receive JWT token

Request:
{
"username": "admin",
"password": "1234"
}

Response:
{
"token": "JWT_TOKEN"
}

---

## 🏪 Outlet Management

### POST /outlet/add

Create a new outlet (Admin only)

Request:
{
"name": "Store A",
"location": "Hyderabad",
"type": "store"
}

---

### GET /outlet/all

Get all outlets

---

## 💊 Medicine

### POST /medicine/add

Add new medicine

Request:
{
"name": "Paracetamol",
"description": "Fever",
"price": 50,
"cost_price": 30,
"category": "tablet"
}

---

## 🧩 Generic Products

Product endpoints use the same records as `/medicine` and require the existing
JWT `Authorization: Bearer <token>` header. The underlying `medicines` table
and IDs remain stable for existing batches and pharmacy sales history.

### POST /products/add

Add a product. `name` or `product_name` and `price` or `selling_price` are
accepted. `cost_price` is required; SKU is optional and unique when supplied.

Request:
```json
{
  "name": "Wireless Mouse",
  "description": "Bluetooth mouse",
  "sku": "ELEC-MOUSE-01",
  "category": "Computer Accessories",
  "selling_price": 25.5,
  "cost_price": 12.0,
  "unit": "piece",
  "industry_classification": "electronics"
}
```

Success response (`201`) contains `message` and a `product` object with its ID,
catalog fields, and legacy `name`/`price` aliases.

### GET /products/all

List all products, including existing pharmacy products. Responses retain the
legacy `name` and `price` fields.

### GET /products/<id>

Fetch one product; returns `404` if it does not exist.

The additive schema migration runs automatically at startup. It adds only
missing product columns and a unique SKU index; it does not rename or drop
tables or change existing IDs. Back up the database before production rollout,
then start the app with `python backend/app.py`.

---

## 📦 Batch

### POST /batch/add

Add stock batch

Request:
{
"medicine_id": 1,
"batch_number": "B1",
"expiry_date": "2026-12-31",
"quantity": 100,
"outlet_id": 1
}

---

## 💰 Sales

### POST /sales/sell

Sell medicine

Request:
{
"medicine_id": 1,
"quantity": 5,
"outlet_id": 1
}

Response:
{
"message": "Sale completed",
"invoice": {
"total_price": 250,
"profit": 100
}
}

---

## 🤖 AI

### GET /ai/replenishment

Get restock suggestions

---

### GET /ai/anomalies

Detect unusual transactions

---

### POST /ai/chat

Ask business questions

Request:
{
"query": "Which medicine sold most?"
}

---

## 📊 Reports

### GET /report/revenue

### GET /report/profit

### GET /report/outlet-performance
