# 🛒 SmartShop AI – AI-Powered E-Commerce Platform

SmartShop AI is a modern e-commerce web application built using Python Flask and MySQL. It provides an interactive online shopping experience with AI-powered assistance, personalized product recommendations, product comparison, wishlist management, and order tracking.

The project aims to make online shopping smarter, easier, and more personalized.

## 🚀 Features

### 🛍️ Shopping Experience
- Modern e-commerce storefront
- Product categories and search
- Product details with images and variants
- Shopping cart management
- Wishlist functionality
- Product comparison
- Recently viewed products

### 🤖 AI-Powered Features
- Gemini AI shopping assistant
- AI-powered product assistance
- Personalized product recommendations
- Product discovery support

### 📦 Order Management
- Checkout system
- Order history
- Order status tracking
- Coupon and discount support
- Flash sale functionality

### 👨‍💼 Admin Features
- Admin dashboard
- Product management
- Inventory management
- Order management
- Flash sale management

### 🔐 User Management
- User registration and login
- Session-based authentication
- Customer account page
- User activity tracking

## 🛠️ Technologies Used

| Technology | Purpose |
|---|---|
| Python | Backend programming |
| Flask | Web framework |
| MySQL | Database |
| HTML5 | Page structure |
| CSS3 | Styling |
| JavaScript | Frontend functionality |
| Bootstrap | Responsive UI components |
| Gemini API | AI shopping assistant |
| GitHub | Version control and project hosting |

## 📁 Project Structure

```text
SmartShop-AI/
│
├── app.py
├── requirements.txt
├── .env.example
│
├── templates/
│   ├── index.html
│   ├── login.html
│   ├── register.html
│   ├── account.html
│   ├── cart.html
│   ├── orders.html
│   └── admin.html
│
├── static/
│   ├── app.js
│   ├── style.css
│   ├── images/
│   └── uploads/
│
└── README.md
```

*Note: The structure above is illustrative. Your actual project may contain additional files and folders.*

## ⚙️ Installation and Setup

### 1. Clone the Repository

```bash
git clone https://github.com/YOUR-USERNAME/SmartShop-AI.git
```

### 2. Open Project Folder

```bash
cd SmartShop-AI
```

### 3. Create Virtual Environment

```bash
python -m venv venv
```

Activate it on Windows:

```powershell
venv\Scripts\activate
```

### 4. Install Dependencies

```bash
pip install -r requirements.txt
```

### 5. Configure Environment Variables

Create a `.env` file in the project root directory.

Add your own configuration:

```env
FLASK_SECRET_KEY=your_secret_key
DB_HOST=localhost
DB_USER=root
DB_PASSWORD=your_mysql_password
DB_NAME=smart_ecommerce
GEMINI_API_KEY=your_gemini_api_key
```

Never upload your actual `.env` file or API keys to GitHub.

### 6. Database Setup

1. Open MySQL Workbench.
2. Create a database named `smart_ecommerce`.
3. Import or execute the project's database schema and required SQL setup.
4. Configure your database credentials in `.env`.

### 7. Run the Application

```bash
python app.py
```

Open your browser:

```text
http://127.0.0.1:5000
```

## 🔒 Security

- Keep API keys and database passwords private.
- Do not commit `.env` files.
- Do not upload virtual environments.
- Use secure password hashing.
- Configure production security settings before deployment.

## 🎯 Project Objective

The main objective of SmartShop AI is to combine traditional e-commerce functionality with AI-powered assistance to improve product discovery and the overall shopping experience.

## 👨‍💻 Developer

**Developed as a Full Stack + AI-based academic and portfolio project.**

### 📌 Future Enhancements
- Advanced visual product search
- More intelligent product recommendations
- Payment gateway integration
- Improved AI-based shopping personalization

---

⭐ If you find this project interesting, consider giving the repository a star!
