import os
import json
from functools import wraps
import uuid
from werkzeug.utils import secure_filename
import requests
from google import genai

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from datetime import datetime


import mysql.connector
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request, session, redirect, url_for
from werkzeug.security import generate_password_hash, check_password_hash

load_dotenv()

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 10 * 1024 * 1024

PRODUCT_UPLOAD_FOLDER = os.path.join(
    app.root_path, 'static', 'uploads', 'products'
)

ALLOWED_PRODUCT_IMAGE_EXTENSIONS = {
    'png', 'jpg', 'jpeg', 'webp'
}

os.makedirs(PRODUCT_UPLOAD_FOLDER, exist_ok=True)

app.secret_key = os.getenv('FLASK_SECRET_KEY', 'dev-key-change-before-deployment')

def get_db():
    return mysql.connector.connect(
        host=os.getenv('MYSQL_HOST', 'localhost'),
        user=os.getenv('MYSQL_USER', 'root'),
        password=os.getenv('MYSQL_PASSWORD', ''),
        database=os.getenv('MYSQL_DATABASE', 'smart_ecommerce')
    )

def parse_features(value):
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        return [value]
    if isinstance(value, str):
        try:
            result = json.loads(value)
            if isinstance(result, list):
                return result
            if isinstance(result, dict):
                return [result]
        except (json.JSONDecodeError, TypeError):
            pass
    return []

def prepare_product(product):
    if product:
        product['features'] = parse_features(product.get('features'))
    return product

def prepare_products(products):
    return [prepare_product(p) for p in products]

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if 'user_id' not in session:
            return jsonify({'error': 'Please login first'}), 401
        return fn(*args, **kwargs)
    return wrapper


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):

        if 'user_id' not in session:
            return jsonify({'error': 'Please login first'}), 401

        if session.get('user_role') != 'admin':
            return jsonify({'error': 'Admin access required'}), 403

        return fn(*args, **kwargs)

    return wrapper


def get_positive_int(value, default=None):
    try:
        number = int(value)
        if number < 1:
            return None
        return number
    except (ValueError, TypeError):
        return default

CATEGORIES = [
    {'name': 'All', 'icon': '▦'},
    {'name': 'Fashion', 'icon': '👕'},
    {'name': 'Mobiles', 'icon': '📱'},
    {'name': 'Electronics', 'icon': '💻'},
    {'name': 'Beauty', 'icon': '💄'},
    {'name': 'Home', 'icon': '🏠'}
]

CATEGORY_MAP = {
    'Fashion': [
        'Fashion', 'Accessories', 'mens-shirts', 'tops',
        'womens-dresses', 'womens-shoes', 'mens-shoes',
        'mens-watches', 'womens-watches', 'sunglasses'
    ],
    'Mobiles': ['smartphones', 'mobile-accessories'],
    'Electronics': ['Electronics', 'electronics', 'laptops', 'tablets'],
    'Beauty': ['Beauty', 'beauty', 'fragrances', 'skin-care'],
    'Home': ['Home', 'furniture', 'home-decoration', 'kitchen-accessories']
}

@app.route('/')
def home():
    return render_template('index.html')

@app.route('/login')
def login_page():
    if 'user_id' in session:
        return redirect(url_for('home'))
    return render_template('login.html')

@app.route('/register')
def register_page():
    if 'user_id' in session:
        return redirect(url_for('home'))
    return render_template('register.html')

@app.route('/account')
def account_page():
    if 'user_id' not in session:
        return redirect(url_for('login_page'))
    return render_template('account.html')

@app.route('/cart')
def cart_page():
    if 'user_id' not in session:
        return redirect(url_for('login_page'))
    return render_template('cart.html')

@app.route('/orders')
def orders_page():
    if 'user_id' not in session:
        return redirect(url_for('login_page'))
    return render_template('orders.html')

@app.route("/compare")
def compare_page():
    return render_template("compare.html")

# ORDER SUCCESS PAGE
@app.route('/order-success/<int:order_id>')
def order_success_page(order_id):
    if 'user_id' not in session:
        return redirect(url_for('login_page'))

    conn = get_db()
    cur = conn.cursor(dictionary=True)
    try:
        cur.execute(
            """
            SELECT id, total, status, created_at,
                   delivery_name, delivery_phone, delivery_address,
                   payment_method
            FROM orders
            WHERE id = %s AND user_id = %s
            """,
            (order_id, session['user_id'])
        )
        order = cur.fetchone()

        if not order:
            return 'Order not found', 404

        order['total'] = float(order['total'])
        return render_template('order_success.html', order=order)

    finally:
        cur.close()
        conn.close()

# PRODUCT DETAILS
@app.route('/product/<int:product_id>')
@login_required
def product_details(product_id):
    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        cur.execute(
            """
            SELECT id, name, category, description,
                   price, stock, image_url, features,
                   brand, sku, specifications
            FROM products
            WHERE id = %s
            """,
            (product_id,)
        )

        product = prepare_product(cur.fetchone())

        if not product:
            return 'Product not found', 404

        cur.execute(
            """
            SELECT id, image_url, is_primary
            FROM product_images
            WHERE product_id = %s
            ORDER BY is_primary DESC, id ASC
            """,
            (product_id,)
        )

        product['images'] = cur.fetchall()

        if product.get('image_url'):
            existing_urls = [
                image['image_url'] for image in product['images']
            ]

            if product['image_url'] not in existing_urls:
                product['images'].insert(
                    0,
                    {
                        'id': 0,
                        'image_url': product['image_url'],
                        'is_primary': True
                    }
                )

        cur.execute(
            """
            SELECT id, variant_name, variant_value, price, stock
            FROM product_variants
            WHERE product_id = %s
            ORDER BY variant_name, id
            """,
            (product_id,)
        )

        product['variants'] = cur.fetchall()

        specifications = product.get('specifications')

        if isinstance(specifications, str):
            try:
                specifications = json.loads(specifications)
            except (ValueError, TypeError):
                specifications = {}

        product['specifications'] = specifications or {}

        cur.execute(
            """
            INSERT INTO user_activity
                (user_id, product_id, activity_type)
            VALUES (%s, %s, 'view')
            """,
            (session['user_id'], product_id)
        )

        conn.commit()
        return render_template('product.html', product=product)

    finally:
        cur.close()
        conn.close()

# REGISTER
@app.route('/api/register', methods=['POST'])
def register():
    data = request.get_json(silent=True) or {}

    name = str(data.get('name', '')).strip()
    email = str(data.get('email', '')).strip().lower()
    password = data.get('password', '')

    if not name or not email or not isinstance(password, str):
        return jsonify({
            'error': 'Name, email aur password enter karein'
        }), 400

    if len(password) < 8:
        return jsonify({
            'error': 'Password kam se kam 8 characters ka hona chahiye'
        }), 400

    conn = get_db()
    cur = conn.cursor()

    try:
        cur.execute(
            """
            INSERT INTO users (name, email, password_hash)
            VALUES (%s, %s, %s)
            """,
            (name, email, generate_password_hash(password))
        )

        conn.commit()

        return jsonify({
            'message': 'Registration successful. Ab login karein.',
            'redirect': '/login'
        }), 201

    except mysql.connector.IntegrityError:
        conn.rollback()
        return jsonify({
            'error': 'Ye email pehle se registered hai'
        }), 409

    finally:
        cur.close()
        conn.close()

# LOGIN
@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json(silent=True) or {}

    email = str(data.get('email', '')).strip().lower()
    password = data.get('password', '')

    if not email or not isinstance(password, str) or not password:
        return jsonify({
            'error': 'Email aur password enter karein'
        }), 400

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        cur.execute(
            """
            SELECT id, name, email, password_hash, role
            FROM users
            WHERE email = %s
            """,
            (email,)
        )

        user = cur.fetchone()

        if not user or not check_password_hash(
            user['password_hash'], password
        ):
            return jsonify({
                'error': 'Email ya password galat hai'
            }), 401

        session.clear()
        session['user_id'] = user['id']
        session['user_name'] = user['name']
        session['user_email'] = user['email']
        session['user_role'] = user['role']

        return jsonify({
            'message': 'Login successful',
            'name': user['name'],
            'redirect': '/'
        })

    finally:
        cur.close()
        conn.close()

# LOGOUT
@app.route('/api/logout', methods=['POST', 'GET'])
def logout():
    session.clear()
    return jsonify({
        'success': True,
        'message': 'Logout successful',
        'redirect': '/'
    })

@app.route('/logout', methods=['GET', 'POST'])
def logout_alias():
    session.clear()
    return redirect(url_for('home'))

# CURRENT USER
@app.route('/api/me')
def me():
    if 'user_id' not in session:
        return jsonify({'logged_in': False}), 401

    return jsonify({
        'logged_in': True,
        'id': session['user_id'],
        'name': session.get('user_name'),
        'email': session.get('user_email')
    })

# CATEGORIES
@app.route('/api/categories')
def get_categories():
    return jsonify(CATEGORIES)

# PRODUCTS + SEARCH + CATEGORY
@app.route('/api/products')
def products():
    search = request.args.get('search', '').strip()
    category_input = request.args.get('category', 'All').strip().lower()

    category_lookup = {
        'all': 'All',
        'fashion': 'Fashion',
        'mobiles': 'Mobiles',
        'electronics': 'Electronics',
        'beauty': 'Beauty',
        'home': 'Home'
    }

    category = category_lookup.get(category_input, category_input)

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        sql = """
            SELECT id, name, category, description,
                   price, stock, image_url, features
            FROM products
            WHERE (
                name LIKE %s
                OR category LIKE %s
                OR description LIKE %s
            )
        """

        search_value = f'%{search}%'
        params = [search_value, search_value, search_value]

        if category in CATEGORY_MAP:
            category_names = CATEGORY_MAP[category]
            placeholders = ', '.join(['%s'] * len(category_names))
            sql += f' AND category IN ({placeholders})'
            params.extend(category_names)

        elif category != 'All':
            return jsonify({'error': 'Unknown category'}), 400

        sql += ' ORDER BY id DESC'
        cur.execute(sql, params)

        return jsonify(prepare_products(cur.fetchall()))

    finally:
        cur.close()
        conn.close()

# SAVE PRODUCT ACTIVITY
@app.route('/api/activity', methods=['POST'])
@login_required
def activity():
    data = request.get_json(silent=True) or {}
    product_id = get_positive_int(data.get('product_id'))

    if not product_id:
        return jsonify({'error': 'Invalid product ID'}), 400

    conn = get_db()
    cur = conn.cursor()

    try:
        cur.execute(
            'SELECT id FROM products WHERE id = %s',
            (product_id,)
        )

        if not cur.fetchone():
            return jsonify({'error': 'Product not found'}), 404

        cur.execute(
            """
            INSERT INTO user_activity
                (user_id, product_id, activity_type)
            VALUES (%s, %s, 'view')
            """,
            (session['user_id'], product_id)
        )

        conn.commit()
        return jsonify({'message': 'Product view saved'})

    finally:
        cur.close()
        conn.close()

# RECOMMENDATIONS
@app.route('/api/recommendations')
def recommendations():
    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        result = []

        if 'user_id' in session:
            cur.execute(
                """
                SELECT p.category
                FROM user_activity a
                JOIN products p ON p.id = a.product_id
                WHERE a.user_id = %s
                ORDER BY a.id DESC
                LIMIT 1
                """,
                (session['user_id'],)
            )

            last_view = cur.fetchone()

            if last_view:
                cur.execute(
                    """
                    SELECT id, name, category, description,
                           price, stock, image_url, features
                    FROM products
                    WHERE category = %s
                      AND id NOT IN (
                          SELECT product_id
                          FROM user_activity
                          WHERE user_id = %s
                      )
                    ORDER BY id DESC
                    LIMIT 8
                    """,
                    (last_view['category'], session['user_id'])
                )

                result = cur.fetchall()

        if not result:
            cur.execute(
                """
                SELECT id, name, category, description,
                       price, stock, image_url, features
                FROM products
                ORDER BY id DESC
                LIMIT 8
                """
            )

            result = cur.fetchall()

        return jsonify(prepare_products(result))

    finally:
        cur.close()
        conn.close()

# RECENTLY VIEWED
@app.route('/api/recently-viewed')
@login_required
def recently_viewed():
    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        cur.execute(
            """
            SELECT
                p.id, p.name, p.category, p.description,
                p.price, p.stock, p.image_url, p.features,
                recent.last_viewed
            FROM (
                SELECT product_id, MAX(id) AS last_viewed
                FROM user_activity
                WHERE user_id = %s
                  AND activity_type = 'view'
                GROUP BY product_id
            ) AS recent
            JOIN products p ON p.id = recent.product_id
            ORDER BY recent.last_viewed DESC
            LIMIT 8
            """,
            (session['user_id'],)
        )

        return jsonify(prepare_products(cur.fetchall()))

    finally:
        cur.close()
        conn.close()

# GET CART
@app.route('/api/cart', methods=['GET'])
@login_required
def get_cart():
    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        cur.execute(
            """
            SELECT
                c.id AS cart_item_id,
                c.product_id,
                c.variant_id,
                p.name,
                p.image_url,
                p.features,
                c.quantity,
                v.variant_name,
                v.variant_value,
                COALESCE(v.price, p.price) AS unit_price,
                CASE
                    WHEN c.variant_id IS NULL THEN p.stock
                    ELSE v.stock
                END AS stock,
                (
                    COALESCE(v.price, p.price) * c.quantity
                ) AS subtotal
            FROM cart_items c
            JOIN products p ON p.id = c.product_id
            LEFT JOIN product_variants v
                ON v.id = c.variant_id
            WHERE c.user_id = %s
            ORDER BY c.id DESC
            """,
            (session['user_id'],)
        )

        items = cur.fetchall()

        for item in items:
            item['features'] = parse_features(item.get('features'))
            item['unit_price'] = float(item['unit_price'])
            item['subtotal'] = float(item['subtotal'])

        total = sum(item['subtotal'] for item in items)

        return jsonify({
            'items': items,
            'total': round(total, 2)
        })

    finally:
        cur.close()
        conn.close()

# ADD TO CART WITH VARIANT SUPPORT
@app.route('/api/cart', methods=['POST'])
@login_required
def add_to_cart():
    data = request.get_json(silent=True) or {}

    product_id = get_positive_int(data.get('product_id'))
    quantity = get_positive_int(data.get('quantity'), 1)

    if not product_id or not quantity:
        return jsonify({
            'error': 'Invalid product ID or quantity'
        }), 400

    raw_variant_id = data.get('variant_id')
    variant_id = None

    if raw_variant_id not in (None, '', 0, '0'):
        variant_id = get_positive_int(raw_variant_id)

        if not variant_id:
            return jsonify({'error': 'Invalid variant ID'}), 400

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        conn.start_transaction()

        cur.execute(
            """
            SELECT id, price, stock
            FROM products
            WHERE id = %s
            FOR UPDATE
            """,
            (product_id,)
        )

        product = cur.fetchone()

        if not product:
            conn.rollback()
            return jsonify({'error': 'Product not found'}), 404

        if variant_id is not None:
            cur.execute(
                """
                SELECT id, product_id, variant_name,
                       variant_value, price, stock
                FROM product_variants
                WHERE id = %s AND product_id = %s
                FOR UPDATE
                """,
                (variant_id, product_id)
            )

            variant = cur.fetchone()

            if not variant:
                conn.rollback()
                return jsonify({
                    'error': 'Selected variant not found'
                }), 404

            available_stock = int(variant['stock'] or 0)
        else:
            available_stock = int(product['stock'] or 0)

        cur.execute(
            """
            SELECT id, quantity
            FROM cart_items
            WHERE user_id = %s
              AND product_id = %s
              AND variant_id <=> %s
            ORDER BY id ASC
            LIMIT 1
            FOR UPDATE
            """,
            (session['user_id'], product_id, variant_id)
        )

        existing = cur.fetchone()

        new_quantity = quantity + (
            int(existing['quantity']) if existing else 0
        )

        if new_quantity > available_stock:
            conn.rollback()
            return jsonify({
                'error': 'Not enough stock available',
                'available_stock': available_stock
            }), 400

        if existing:
            cur.execute(
                """
                UPDATE cart_items
                SET quantity = %s
                WHERE id = %s AND user_id = %s
                """,
                (new_quantity, existing['id'], session['user_id'])
            )
            cart_item_id = existing['id']

        else:
            cur.execute(
                """
                INSERT INTO cart_items
                    (user_id, product_id, quantity, variant_id)
                VALUES (%s, %s, %s, %s)
                """,
                (session['user_id'], product_id, quantity, variant_id)
            )
            cart_item_id = cur.lastrowid

        conn.commit()

        return jsonify({
            'message': 'Product added to cart',
            'cart_item_id': cart_item_id,
            'product_id': product_id,
            'variant_id': variant_id,
            'quantity': new_quantity
        })

    except Exception:
        conn.rollback()
        raise

    finally:
        cur.close()
        conn.close()

# REMOVE FROM CART
@app.route('/api/cart/<int:product_id>', methods=['DELETE'])
@login_required
def remove_from_cart(product_id):
    raw_variant_id = request.args.get('variant_id')
    variant_id = None

    if raw_variant_id not in (None, ''):
        variant_id = get_positive_int(raw_variant_id)

        if not variant_id:
            return jsonify({'error': 'Invalid variant ID'}), 400

    conn = get_db()
    cur = conn.cursor()

    try:
        cur.execute(
            """
            DELETE FROM cart_items
            WHERE user_id = %s
              AND product_id = %s
              AND variant_id <=> %s
            """,
            (session['user_id'], product_id, variant_id)
        )

        conn.commit()
        return jsonify({'message': 'Cart item removed'})

    finally:
        cur.close()
        conn.close()


# ==================================================
# COUPON & DISCOUNT SYSTEM
# ==================================================

def calculate_coupon_discount(coupon, subtotal):
    """Calculate a safe coupon discount using Decimal."""
    subtotal = Decimal(str(subtotal))
    value = Decimal(str(coupon['discount_value']))
    minimum = Decimal(str(coupon['min_order_amount'] or 0))

    if subtotal < minimum:
        raise ValueError(
            f"Minimum order amount is Rs. {minimum:.2f}"
        )

    if coupon['discount_type'] == 'percentage':
        discount = subtotal * value / Decimal('100')

        if coupon['max_discount'] is not None:
            maximum = Decimal(str(coupon['max_discount']))
            discount = min(discount, maximum)

    else:
        discount = value

    discount = min(discount, subtotal)

    return discount.quantize(
        Decimal('0.01'),
        rounding=ROUND_HALF_UP
    )


def get_cart_subtotal(cur, user_id):
    cur.execute(
        """
        SELECT
            COALESCE(
                SUM(COALESCE(v.price, p.price) * c.quantity),
                0
            ) AS subtotal
        FROM cart_items c
        JOIN products p ON p.id = c.product_id
        LEFT JOIN product_variants v ON v.id = c.variant_id
        WHERE c.user_id = %s
        """,
        (user_id,)
    )

    result = cur.fetchone()
    return Decimal(str(result['subtotal'] or 0)).quantize(
        Decimal('0.01'),
        rounding=ROUND_HALF_UP
    )


def validate_coupon(cur, code, subtotal, lock=False):
    code = str(code or '').strip().upper()

    if not code:
        raise ValueError('Please enter a coupon code')

    query = """
        SELECT id, code, discount_type, discount_value,
               min_order_amount, max_discount, usage_limit,
               used_count, start_date, end_date, is_active
        FROM coupons
        WHERE code = %s
    """

    if lock:
        query += " FOR UPDATE"

    cur.execute(query, (code,))
    coupon = cur.fetchone()

    if not coupon:
        raise ValueError('Invalid coupon code')

    if not coupon['is_active']:
        raise ValueError('This coupon is inactive')

    now = datetime.now()

    if coupon['start_date'] and now < coupon['start_date']:
        raise ValueError('This coupon is not active yet')

    if coupon['end_date'] and now > coupon['end_date']:
        raise ValueError('This coupon has expired')

    if (
        coupon['usage_limit'] is not None
        and coupon['used_count'] >= coupon['usage_limit']
    ):
        raise ValueError('This coupon usage limit has been reached')

    discount = calculate_coupon_discount(coupon, subtotal)

    if discount <= 0:
        raise ValueError('This coupon does not provide a discount')

    return coupon, discount


# CUSTOMER: APPLY COUPON
@app.route('/api/coupons/apply', methods=['POST'])
@login_required
def apply_coupon():

    data = request.get_json(silent=True) or {}
    code = str(data.get('code', '')).strip().upper()

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        subtotal = get_cart_subtotal(cur, session['user_id'])

        if subtotal <= 0:
            return jsonify({'error': 'Your cart is empty'}), 400

        coupon, discount = validate_coupon(cur, code, subtotal)

        session['applied_coupon'] = coupon['code']

        return jsonify({
            'success': True,
            'message': 'Coupon applied successfully!',
            'coupon_code': coupon['code'],
            'subtotal': float(subtotal),
            'discount': float(discount),
            'total': float(subtotal - discount)
        })

    except ValueError as error:
        return jsonify({'error': str(error)}), 400

    finally:
        cur.close()
        conn.close()


# CUSTOMER: REMOVE COUPON
@app.route('/api/coupons/remove', methods=['POST'])
@login_required
def remove_coupon():

    session.pop('applied_coupon', None)

    return jsonify({
        'success': True,
        'message': 'Coupon removed successfully'
    })


# CUSTOMER: GET CURRENT COUPON SUMMARY
@app.route('/api/coupons/summary')
@login_required
def coupon_summary():

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        subtotal = get_cart_subtotal(cur, session['user_id'])
        code = session.get('applied_coupon')

        if not code:
            return jsonify({
                'coupon_applied': False,
                'subtotal': float(subtotal),
                'discount': 0,
                'total': float(subtotal)
            })

        try:
            coupon, discount = validate_coupon(cur, code, subtotal)

            return jsonify({
                'coupon_applied': True,
                'coupon_code': coupon['code'],
                'subtotal': float(subtotal),
                'discount': float(discount),
                'total': float(subtotal - discount)
            })

        except ValueError:
            session.pop('applied_coupon', None)

            return jsonify({
                'coupon_applied': False,
                'subtotal': float(subtotal),
                'discount': 0,
                'total': float(subtotal),
                'message': 'Previously applied coupon is no longer valid'
            })

    finally:
        cur.close()
        conn.close()


# ADMIN: VIEW COUPONS
@app.route('/api/admin/coupons')
@admin_required
def admin_get_coupons():

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        cur.execute("""
            SELECT id, code, discount_type, discount_value,
                   min_order_amount, max_discount, usage_limit,
                   used_count, start_date, end_date, is_active,
                   created_at
            FROM coupons
            ORDER BY id DESC
        """)

        coupons = cur.fetchall()

        for coupon in coupons:
            for field in (
                'discount_value', 'min_order_amount', 'max_discount'
            ):
                if coupon[field] is not None:
                    coupon[field] = float(coupon[field])

            for field in ('start_date', 'end_date', 'created_at'):
                if coupon[field]:
                    coupon[field] = coupon[field].isoformat(sep=' ')

        return jsonify(coupons)

    finally:
        cur.close()
        conn.close()


# ADMIN: CREATE COUPON
@app.route('/api/admin/coupons', methods=['POST'])
@admin_required
def admin_create_coupon():

    data = request.get_json(silent=True) or {}

    code = str(data.get('code', '')).strip().upper()
    discount_type = str(data.get('discount_type', '')).strip().lower()

    if not code or len(code) > 50:
        return jsonify({'error': 'Enter a valid coupon code'}), 400

    if not code.replace('_', '').replace('-', '').isalnum():
        return jsonify({
            'error': 'Coupon code can contain letters, numbers, - and _ only'
        }), 400

    if discount_type not in ('percentage', 'fixed'):
        return jsonify({'error': 'Invalid discount type'}), 400

    try:
        value = Decimal(str(data.get('discount_value')))
        minimum = Decimal(str(data.get('min_order_amount', 0) or 0))

        max_discount_raw = data.get('max_discount')
        max_discount = (
            Decimal(str(max_discount_raw))
            if max_discount_raw not in (None, '')
            else None
        )

        usage_raw = data.get('usage_limit')
        usage_limit = (
            int(usage_raw)
            if usage_raw not in (None, '')
            else None
        )

        start_raw = str(data.get('start_date', '')).strip()
        end_raw = str(data.get('end_date', '')).strip()

        start_date = (
            datetime.fromisoformat(start_raw)
            if start_raw else datetime.now()
        )

        end_date = (
            datetime.fromisoformat(end_raw)
            if end_raw else None
        )

        if value <= 0 or minimum < 0:
            raise ValueError

        if discount_type == 'percentage' and value > 100:
            return jsonify({
                'error': 'Percentage discount cannot exceed 100'
            }), 400

        if max_discount is not None and max_discount <= 0:
            raise ValueError

        if usage_limit is not None and usage_limit < 1:
            raise ValueError

        if end_date and end_date <= start_date:
            return jsonify({
                'error': 'End date must be after start date'
            }), 400

    except (ValueError, TypeError, InvalidOperation):
        return jsonify({
            'error': 'Please enter valid discount, limit and date values'
        }), 400

    conn = get_db()
    cur = conn.cursor()

    try:
        cur.execute("""
            INSERT INTO coupons
                (code, discount_type, discount_value,
                 min_order_amount, max_discount, usage_limit,
                 start_date, end_date, is_active)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 1)
        """, (
            code, discount_type, float(value), float(minimum),
            float(max_discount) if max_discount is not None else None,
            usage_limit, start_date, end_date
        ))

        conn.commit()

        return jsonify({
            'success': True,
            'message': 'Coupon created successfully',
            'coupon_id': cur.lastrowid
        }), 201

    except mysql.connector.IntegrityError:
        conn.rollback()
        return jsonify({
            'error': 'This coupon code already exists'
        }), 409

    finally:
        cur.close()
        conn.close()


# ADMIN: UPDATE COUPON ACTIVE STATUS
@app.route('/api/admin/coupons/<int:coupon_id>/status', methods=['POST'])
@admin_required
def admin_update_coupon_status(coupon_id):

    data = request.get_json(silent=True) or {}
    is_active = data.get('is_active')

    if is_active not in (True, False, 0, 1):
        return jsonify({'error': 'Invalid coupon status'}), 400

    conn = get_db()
    cur = conn.cursor()

    try:
        cur.execute("""
            UPDATE coupons
            SET is_active = %s
            WHERE id = %s
        """, (int(bool(is_active)), coupon_id))

        conn.commit()

        if cur.rowcount == 0:
            return jsonify({'error': 'Coupon not found'}), 404

        return jsonify({
            'success': True,
            'message': 'Coupon status updated'
        })

    finally:
        cur.close()
        conn.close()


# ADMIN: DELETE COUPON
@app.route('/api/admin/coupons/<int:coupon_id>', methods=['DELETE'])
@admin_required
def admin_delete_coupon(coupon_id):

    conn = get_db()
    cur = conn.cursor()

    try:
        cur.execute(
            "DELETE FROM coupons WHERE id = %s",
            (coupon_id,)
        )

        conn.commit()

        if cur.rowcount == 0:
            return jsonify({'error': 'Coupon not found'}), 404

        return jsonify({
            'success': True,
            'message': 'Coupon deleted successfully'
        })

    finally:
        cur.close()
        conn.close()



# CHECKOUT WITH COUPON, DELIVERY DETAILS AND PAYMENT METHOD
@app.route('/api/checkout', methods=['POST'])
@login_required

def checkout():

    data = request.get_json(silent=True) or {}

    delivery_name = str(data.get('full_name', '')).strip()
    delivery_phone = ''.join(
        ch for ch in str(data.get('phone', '')) if ch.isdigit()
    )
    street_address = str(data.get('address', '')).strip()
    city = str(data.get('city', '')).strip()
    state = str(data.get('state', '')).strip()
    pincode = ''.join(
        ch for ch in str(data.get('pincode', '')) if ch.isdigit()
    )
    payment_method = str(
        data.get('payment_method', 'COD')
    ).strip().upper()

    if len(delivery_name) < 2:
        return jsonify({'error': 'Please enter your full name'}), 400

    if len(delivery_phone) != 10:
        return jsonify({
            'error': 'Enter a valid 10-digit mobile number'
        }), 400

    if not street_address or not city or not state:
        return jsonify({
            'error': 'Please complete your delivery address'
        }), 400

    if len(pincode) != 6:
        return jsonify({
            'error': 'Enter a valid 6-digit PIN code'
        }), 400

    if payment_method not in ('COD', 'UPI', 'CARD'):
        return jsonify({'error': 'Invalid payment method'}), 400

    delivery_address = f'{street_address}, {city}, {state} - {pincode}'
    coupon_code = session.get('applied_coupon')

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        conn.start_transaction()

        cur.execute(
            """
            SELECT
                c.id AS cart_item_id,
                c.product_id,
                c.variant_id,
                c.quantity,
                p.price AS product_price,
                p.stock AS product_stock,
                v.stock AS variant_stock,
                COALESCE(v.price, p.price) AS unit_price,
                fs.discount_percentage AS flash_discount_percentage
            FROM cart_items c
            JOIN products p ON p.id = c.product_id
            LEFT JOIN product_variants v ON v.id = c.variant_id
            LEFT JOIN (
                SELECT
                    product_id,
                    MAX(discount_percentage) AS discount_percentage
                FROM flash_sales
                WHERE is_active = 1
                  AND NOW() BETWEEN start_time AND end_time
                GROUP BY product_id
            ) fs ON fs.product_id = p.id
            WHERE c.user_id = %s
            FOR UPDATE
            """,
            (session['user_id'],)
        )

        items = cur.fetchall()

        if not items:
            conn.rollback()
            return jsonify({'error': 'Your cart is empty'}), 400

        original_subtotal = Decimal('0.00')
        flash_sale_discount = Decimal('0.00')

        for item in items:
            available_stock = (
                item['variant_stock']
                if item['variant_id'] is not None
                else item['product_stock']
            )

            if available_stock is None or item['quantity'] > available_stock:
                conn.rollback()
                return jsonify({
                    'error': 'A product or selected variant is out of stock'
                }), 400

            original_price = Decimal(str(item['unit_price']))
            quantity = int(item['quantity'])

            original_subtotal += original_price * quantity

            percentage = item['flash_discount_percentage']

            if percentage is not None:
                percentage = Decimal(str(percentage))

                sale_price = (
                    original_price *
                    (Decimal('100') - percentage) /
                    Decimal('100')
                ).quantize(
                    Decimal('0.01'),
                    rounding=ROUND_HALF_UP
                )

                flash_sale_discount += (
                    (original_price - sale_price) * quantity
                )

                item['unit_price'] = sale_price

        original_subtotal = original_subtotal.quantize(
            Decimal('0.01'),
            rounding=ROUND_HALF_UP
        )

        flash_sale_discount = flash_sale_discount.quantize(
            Decimal('0.01'),
            rounding=ROUND_HALF_UP
        )

        # Subtotal after Flash Sale discount
        subtotal = (original_subtotal - flash_sale_discount).quantize(
            Decimal('0.01'),
            rounding=ROUND_HALF_UP
        )

        # Revalidate coupon after Flash Sale discount
        discount = Decimal('0.00')
        final_total = subtotal

        if coupon_code:
            try:
                coupon, discount = validate_coupon(
                    cur, coupon_code, subtotal, lock=True
                )
            except ValueError as error:
                conn.rollback()
                session.pop('applied_coupon', None)
                return jsonify({
                    'error': str(error) +
                    '. Please apply a valid coupon again.'
                }), 400

            final_total = (subtotal - discount).quantize(
                Decimal('0.01'),
                rounding=ROUND_HALF_UP
            )

            cur.execute(
                """
                UPDATE coupons
                SET used_count = used_count + 1
                WHERE id = %s
                """,
                (coupon['id'],)
            )

        total_discount = (
            flash_sale_discount + discount
        ).quantize(
            Decimal('0.01'),
            rounding=ROUND_HALF_UP
        )
        
        cur.execute(
            """
            INSERT INTO orders
            (user_id, total, subtotal, discount_amount,
            flash_sale_discount, coupon_code, delivery_name,
            delivery_phone, delivery_address, payment_method)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                session['user_id'],
                float(final_total),
                float(original_subtotal),
                float(total_discount),
                float(flash_sale_discount),
                coupon_code if coupon_code else None,
                delivery_name,
                delivery_phone,
                delivery_address,
                payment_method
            )
        )


        order_id = cur.lastrowid

        for item in items:
            cur.execute(
                """
                INSERT INTO order_items
                    (order_id, product_id, quantity, price, variant_id)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    order_id,
                    item['product_id'],
                    item['quantity'],
                    item['unit_price'],
                    item['variant_id']
                )
            )

            if item['variant_id'] is not None:
                cur.execute(
                    """
                    UPDATE product_variants
                    SET stock = stock - %s
                    WHERE id = %s
                    """,
                    (item['quantity'], item['variant_id'])
                )
            else:
                cur.execute(
                    """
                    UPDATE products
                    SET stock = stock - %s
                    WHERE id = %s
                    """,
                    (item['quantity'], item['product_id'])
                )

        cur.execute(
            'DELETE FROM cart_items WHERE user_id = %s',
            (session['user_id'],)
        )

        conn.commit()

        session.pop('applied_coupon', None)

        return jsonify({
            'message': 'Order placed successfully',
            'order_id': order_id,
            'original_subtotal': float(original_subtotal),
            'flash_sale_discount': float(flash_sale_discount),
            'subtotal': float(subtotal),
            'coupon_discount': float(discount),
            'discount': float(total_discount),
            'coupon_code': coupon_code,
            'total': float(final_total),
            'redirect': url_for(
                'order_success_page',
                order_id=order_id
            )
        }), 201

    except Exception:
        conn.rollback()
        app.logger.exception('Checkout failed')
        return jsonify({
            'error': 'Checkout failed. Please try again.'
        }), 500

    finally:
        cur.close()
        conn.close()


# CANCEL ORDER API
@app.route('/api/orders/<int:order_id>/cancel', methods=['POST'])
@login_required
def cancel_order(order_id):

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        conn.start_transaction()

        # Check order belongs to logged-in user
        cur.execute(
            """
            SELECT id, status
            FROM orders
            WHERE id = %s AND user_id = %s
            FOR UPDATE
            """,
            (order_id, session['user_id'])
        )

        order = cur.fetchone()

        if not order:
            conn.rollback()
            return jsonify({'error': 'Order not found'}), 404

        current_status = str(order['status'] or '').strip().lower()

        if current_status not in ('pending', 'placed'):
            conn.rollback()
            return jsonify({
                'error': 'Only Pending orders can be cancelled'
            }), 400

        # Get ordered products
        cur.execute(
            """
            SELECT product_id, variant_id, quantity
            FROM order_items
            WHERE order_id = %s
            FOR UPDATE
            """,
            (order_id,)
        )

        items = cur.fetchall()

        if not items:
            conn.rollback()
            return jsonify({
                'error': 'Order items not found'
            }), 400

        # Restore stock
        for item in items:

            if item['variant_id'] is not None:

                cur.execute(
                    """
                    UPDATE product_variants
                    SET stock = stock + %s
                    WHERE id = %s AND product_id = %s
                    """,
                    (
                        item['quantity'],
                        item['variant_id'],
                        item['product_id']
                    )
                )

                if cur.rowcount != 1:
                    raise Exception('Variant stock could not be restored')

            else:

                cur.execute(
                    """
                    UPDATE products
                    SET stock = stock + %s
                    WHERE id = %s
                    """,
                    (item['quantity'], item['product_id'])
                )

                if cur.rowcount != 1:
                    raise Exception('Product stock could not be restored')

        # Change order status
        cur.execute(
            """
            UPDATE orders
            SET status = 'Cancelled'
            WHERE id = %s AND user_id = %s
            """,
            (order_id, session['user_id'])
        )

        conn.commit()

        return jsonify({
            'success': True,
            'message': 'Order cancelled successfully. Stock restored.',
            'order_id': order_id,
            'status': 'Cancelled'
        })

    except Exception:
        conn.rollback()
        app.logger.exception('Order cancellation failed')
        return jsonify({
            'error': 'Order cancel nahi ho paya. Please try again.'
        }), 500

    finally:
        cur.close()
        conn.close()


# ORDER TRACKING PAGE
@app.route('/order-tracking/<int:order_id>')
@login_required
def order_tracking(order_id):

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        cur.execute(
            """
            SELECT id, total, status, created_at,
                   delivery_name, delivery_phone, delivery_address
            FROM orders
            WHERE id = %s AND user_id = %s
            """,
            (order_id, session['user_id'])
        )

        order = cur.fetchone()

        if not order:
            return "Order not found", 404

        status = str(order['status'] or 'Placed').strip().lower()

        steps = [
            "Order Placed",
            "Order Confirmed",
            "Shipped",
            "Out for Delivery",
            "Delivered"
        ]

        status_map = {
            "pending": 0,
            "placed": 0,
            "confirmed": 1,
            "shipped": 2,
            "out for delivery": 3,
            "delivered": 4
        }

        current_step = status_map.get(status, 0)

        tracking_steps = []

        for index, step in enumerate(steps):
            tracking_steps.append({
                "name": step,
                "completed": (
                    status != "cancelled" and index <= current_step
                ),
                "current": (
                    status != "cancelled" and index == current_step
                )
            })

        return render_template(
            'order_tracking.html',
            order=order,
            tracking_steps=tracking_steps
        )

    finally:
        cur.close()
        conn.close()



# MY ORDERS API
@app.route('/api/orders')
@login_required
def orders():
    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        cur.execute(
            """
            SELECT
                id,
                total,
                subtotal,
                discount_amount,
                flash_sale_discount,
                coupon_code,
                status,
                created_at,
                delivery_name,
                delivery_phone,
                delivery_address,
                payment_method
            FROM orders
            WHERE user_id = %s
            ORDER BY id DESC
            """,
            (session['user_id'],)
        )

        orders_data = cur.fetchall()

        return jsonify(orders_data)

    finally:
        cur.close()
        conn.close()


# ==================================================
# RETURN & REFUND MANAGEMENT SYSTEM
# ==================================================

# CUSTOMER: SUBMIT RETURN REQUEST
@app.route('/api/orders/<int:order_id>/return', methods=['POST'])
@login_required
def create_return_request(order_id):

    data = request.get_json(silent=True) or {}

    reason = str(data.get('reason', '')).strip()
    description = str(data.get('description', '')).strip()

    allowed_reasons = [
        'Damaged Product',
        'Wrong Product',
        'Defective Product',
        'Product Not as Described',
        'Other'
    ]

    if reason not in allowed_reasons:
        return jsonify({'error': 'Please select a valid return reason'}), 400

    if len(description) > 1000:
        return jsonify({'error': 'Description cannot exceed 1000 characters'}), 400

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        conn.start_transaction()

        cur.execute("""
            SELECT id, status
            FROM orders
            WHERE id = %s AND user_id = %s
            FOR UPDATE
        """, (order_id, session['user_id']))

        order = cur.fetchone()

        if not order:
            conn.rollback()
            return jsonify({'error': 'Order not found'}), 404

        if str(order['status'] or '').strip().lower() != 'delivered':
            conn.rollback()
            return jsonify({
                'error': 'Only delivered orders can be returned'
            }), 400

        cur.execute("""
            SELECT id
            FROM return_requests
            WHERE order_id = %s
              AND user_id = %s
            FOR UPDATE
        """, (order_id, session['user_id']))

        existing = cur.fetchone()

        if existing:
            conn.rollback()
            return jsonify({
                'error': 'Return request already exists for this order'
            }), 409

        cur.execute("""
            INSERT INTO return_requests
                (order_id, user_id, reason, description)
            VALUES (%s, %s, %s, %s)
        """, (
            order_id,
            session['user_id'],
            reason,
            description
        ))

        return_id = cur.lastrowid

        conn.commit()

        return jsonify({
            'success': True,
            'message': 'Return request submitted successfully',
            'return_id': return_id
        }), 201

    except Exception:
        conn.rollback()
        app.logger.exception('Return request failed')

        return jsonify({
            'error': 'Could not submit return request'
        }), 500

    finally:
        cur.close()
        conn.close()


# CUSTOMER: VIEW OWN RETURN REQUESTS
@app.route('/api/returns')
@login_required
def get_my_returns():

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        cur.execute("""
            SELECT
                r.id,
                r.order_id,
                r.reason,
                r.description,
                r.status,
                r.refund_status,
                r.admin_note,
                r.created_at,
                r.updated_at,
                o.total AS order_total
            FROM return_requests r
            JOIN orders o ON o.id = r.order_id
            WHERE r.user_id = %s
            ORDER BY r.id DESC
        """, (session['user_id'],))

        returns = cur.fetchall()

        for item in returns:
            item['order_total'] = float(item['order_total'] or 0)

            for field in ('created_at', 'updated_at'):
                if item[field]:
                    item[field] = item[field].isoformat(sep=' ')

        return jsonify(returns)

    finally:
        cur.close()
        conn.close()


# CUSTOMER: CANCEL PENDING RETURN REQUEST
@app.route('/api/returns/<int:return_id>/cancel', methods=['POST'])
@login_required
def cancel_return_request(return_id):

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        cur.execute("""
            SELECT id, status
            FROM return_requests
            WHERE id = %s AND user_id = %s
            FOR UPDATE
        """, (return_id, session['user_id']))

        return_request = cur.fetchone()

        if not return_request:
            return jsonify({'error': 'Return request not found'}), 404

        if return_request['status'] != 'Pending':
            return jsonify({
                'error': 'Only pending return requests can be cancelled'
            }), 400

        cur.execute("""
            DELETE FROM return_requests
            WHERE id = %s AND user_id = %s
        """, (return_id, session['user_id']))

        conn.commit()

        return jsonify({
            'success': True,
            'message': 'Return request cancelled'
        })

    finally:
        cur.close()
        conn.close()


# ADMIN: VIEW ALL RETURN REQUESTS
@app.route('/api/admin/returns')
@admin_required
def admin_get_returns():

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        cur.execute("""
            SELECT
                r.id,
                r.order_id,
                r.user_id,
                r.reason,
                r.description,
                r.status,
                r.refund_status,
                r.admin_note,
                r.created_at,
                r.updated_at,
                o.total AS order_total,
                u.name AS customer_name,
                u.email AS customer_email
            FROM return_requests r
            JOIN orders o ON o.id = r.order_id
            JOIN users u ON u.id = r.user_id
            ORDER BY r.id DESC
        """)

        returns = cur.fetchall()

        for item in returns:
            item['order_total'] = float(item['order_total'] or 0)

            for field in ('created_at', 'updated_at'):
                if item[field]:
                    item[field] = item[field].isoformat(sep=' ')

        return jsonify(returns)

    finally:
        cur.close()
        conn.close()


# ADMIN: UPDATE RETURN AND REFUND STATUS
@app.route(
    '/api/admin/returns/<int:return_id>/status',
    methods=['POST']
)
@admin_required
def admin_update_return_status(return_id):

    data = request.get_json(silent=True) or {}

    new_status = str(data.get('status', '')).strip()
    refund_status = str(
        data.get('refund_status', 'Not Applicable')
    ).strip()
    admin_note = str(data.get('admin_note', '')).strip()

    allowed_statuses = [
        'Approved',
        'Rejected',
        'Completed'
    ]

    allowed_refund_statuses = [
        'Not Applicable',
        'Pending',
        'Processing',
        'Refunded'
    ]

    if new_status not in allowed_statuses:
        return jsonify({'error': 'Invalid return status'}), 400

    if refund_status not in allowed_refund_statuses:
        return jsonify({'error': 'Invalid refund status'}), 400

    if len(admin_note) > 1000:
        return jsonify({'error': 'Admin note is too long'}), 400

    if new_status == 'Rejected' and refund_status != 'Not Applicable':
        return jsonify({
            'error': 'Rejected returns cannot have a refund status'
        }), 400

    if new_status == 'Completed' and refund_status != 'Refunded':
        return jsonify({
            'error': 'A completed return must have refunded status'
        }), 400

    if new_status == 'Approved' and refund_status == 'Not Applicable':
        return jsonify({
            'error': 'Approved returns must have a refund status'
        }), 400

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        conn.start_transaction()

        cur.execute("""
            SELECT id, status
            FROM return_requests
            WHERE id = %s
            FOR UPDATE
        """, (return_id,))

        return_request = cur.fetchone()

        if not return_request:
            conn.rollback()
            return jsonify({'error': 'Return request not found'}), 404

        if return_request['status'] in ('Rejected', 'Completed'):
            conn.rollback()
            return jsonify({
                'error': 'This return request is already closed'
            }), 400

        cur.execute("""
            UPDATE return_requests
            SET status = %s,
                refund_status = %s,
                admin_note = %s
            WHERE id = %s
        """, (
            new_status,
            refund_status,
            admin_note or None,
            return_id
        ))

        conn.commit()

        return jsonify({
            'success': True,
            'message': 'Return and refund status updated successfully'
        })

    except Exception:
        conn.rollback()
        app.logger.exception('Admin return update failed')

        return jsonify({
            'error': 'Could not update return request'
        }), 500

    finally:
        cur.close()
        conn.close()

# ==========================================
# ADMIN DASHBOARD
# ==========================================

# ADMIN DASHBOARD PAGE
@app.route('/admin')
def admin_dashboard():

    if 'user_id' not in session:
        return redirect(url_for('login_page'))

    if session.get('user_role') != 'admin':
        return redirect(url_for('home'))

    return render_template('admin.html')


# ADMIN DASHBOARD STATISTICS
@app.route('/api/admin/stats')
@admin_required
def admin_stats():

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        cur.execute("""
            SELECT
                (SELECT COUNT(*) FROM users) AS total_customers,
                (SELECT COUNT(*) FROM products) AS total_products,
                (SELECT COUNT(*) FROM orders) AS total_orders,
                (
                    SELECT COALESCE(SUM(total), 0)
                    FROM orders
                    WHERE LOWER(status) != 'cancelled'
                ) AS total_sales
        """)

        stats = cur.fetchone()

        stats['total_sales'] = float(stats['total_sales'] or 0)

        return jsonify(stats)

    finally:
        cur.close()
        conn.close()


# ADMIN: VIEW ALL ORDERS
@app.route('/api/admin/orders')
@admin_required
def admin_get_orders():

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        cur.execute("""
            SELECT
                o.id,
                o.user_id,
                o.total,
                o.status,
                o.created_at,
                o.delivery_name,
                o.delivery_phone,
                o.delivery_address,
                o.payment_method,
                u.name AS customer_name,
                u.email AS customer_email
            FROM orders o
            JOIN users u ON u.id = o.user_id
            ORDER BY o.id DESC
        """)

        orders = cur.fetchall()

        for order in orders:
            order['total'] = float(order['total'] or 0)

        return jsonify(orders)

    finally:
        cur.close()
        conn.close()


# ADMIN: UPDATE ORDER STATUS
@app.route('/api/admin/orders/<int:order_id>/status', methods=['POST'])
@admin_required
def admin_update_order_status(order_id):

    data = request.get_json(silent=True) or {}

    new_status = str(data.get('status', '')).strip()

    allowed_statuses = [
        'Placed',
        'Confirmed',
        'Shipped',
        'Out for Delivery',
        'Delivered'
    ]

    if new_status not in allowed_statuses:
        return jsonify({
            'error': 'Invalid order status'
        }), 400

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        conn.start_transaction()

        cur.execute("""
            SELECT id, status
            FROM orders
            WHERE id = %s
            FOR UPDATE
        """, (order_id,))

        order = cur.fetchone()

        if not order:
            conn.rollback()
            return jsonify({
                'error': 'Order not found'
            }), 404

        current_status = str(
            order['status'] or ''
        ).strip().lower()

        if current_status == 'cancelled':
            conn.rollback()
            return jsonify({
                'error': 'Cancelled order cannot be updated'
            }), 400

        cur.execute("""
            UPDATE orders
            SET status = %s
            WHERE id = %s
        """, (new_status, order_id))

        conn.commit()

        return jsonify({
            'success': True,
            'message': 'Order status updated successfully',
            'status': new_status
        })

    except Exception:
        conn.rollback()
        app.logger.exception('Admin order status update failed')

        return jsonify({
            'error': 'Could not update order status'
        }), 500

    finally:
        cur.close()
        conn.close()



# ==========================================
# ADMIN PRODUCT MANAGEMENT
# ==========================================

def admin_product_json(value, default_value):
    """Validate and convert JSON form values."""
    if not value:
        return default_value

    try:
        return json.loads(value)
    except (ValueError, TypeError):
        raise ValueError("Invalid JSON format")

def save_admin_product_images(uploaded_files):
    """Save valid product images and return their static paths."""
    saved_images = []

    for image in uploaded_files:
        if not image or not image.filename:
            continue

        original_name = secure_filename(image.filename)

        if '.' not in original_name:
            raise ValueError("Invalid image filename")

        extension = original_name.rsplit('.', 1)[1].lower()

        if extension not in ALLOWED_PRODUCT_IMAGE_EXTENSIONS:
            raise ValueError(
                "Only JPG, JPEG, PNG, and WEBP images are allowed"
            )

        filename = f"{uuid.uuid4().hex}.{extension}"
        full_path = os.path.join(PRODUCT_UPLOAD_FOLDER, filename)

        image.save(full_path)

        saved_images.append(
            f"/static/uploads/products/{filename}"
        )

    return saved_images

def parse_admin_variants(raw_variants):
    """Validate product variants submitted as JSON."""
    variants = admin_product_json(raw_variants, [])

    if not isinstance(variants, list):
        raise ValueError("Variants must be a JSON list")

    cleaned = []

    for variant in variants:
        if not isinstance(variant, dict):
            raise ValueError("Each variant must be an object")

        name = str(variant.get('variant_name', '')).strip()
        value = str(variant.get('variant_value', '')).strip()

        if not name or not value:
            raise ValueError(
                "Every variant needs a name and value"
            )

        price = variant.get('price')
        stock = variant.get('stock', 0)

        if price in ('', None):
            price = None
        else:
            price = float(price)
            if price < 0:
                raise ValueError("Variant price cannot be negative")

        stock = int(stock)

        if stock < 0:
            raise ValueError("Variant stock cannot be negative")

        cleaned.append({
            'variant_name': name,
            'variant_value': value,
            'price': price,
            'stock': stock
        })

    return cleaned

def insert_admin_product_variants(cur, product_id, variants):
    for variant in variants:
        cur.execute(
            """
            INSERT INTO product_variants
                (product_id, variant_name, variant_value, price, stock)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (
                product_id,
                variant['variant_name'],
                variant['variant_value'],
                variant['price'],
                variant['stock']
            )
        )

# GET ALL PRODUCTS FOR ADMIN
@app.route('/api/admin/products', methods=['GET'])
@admin_required
def admin_get_products():

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        cur.execute(
            """
            SELECT
                id, name, category, description, price,
                stock, image_url, brand, sku,
                features, specifications
            FROM products
            ORDER BY id DESC
            """
        )

        products = cur.fetchall()

        for product in products:
            product['price'] = float(product['price'] or 0)
            product['features'] = parse_features(
                product.get('features')
            )

            specifications = product.get('specifications')

            if isinstance(specifications, str):
                try:
                    specifications = json.loads(specifications)
                except (ValueError, TypeError):
                    specifications = {}

            product['specifications'] = specifications or {}

            cur.execute(
                """
                SELECT id, variant_name, variant_value, price, stock
                FROM product_variants
                WHERE product_id = %s
                ORDER BY id
                """,
                (product['id'],)
            )

            variants = cur.fetchall()

            for variant in variants:
                if variant['price'] is not None:
                    variant['price'] = float(variant['price'])

            product['variants'] = variants

        return jsonify(products)

    finally:
        cur.close()
        conn.close()

# ADD NEW PRODUCT
@app.route('/api/admin/products', methods=['POST'])
@admin_required
def admin_add_product():

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        name = request.form.get('name', '').strip()
        category = request.form.get('category', '').strip()
        brand = request.form.get('brand', '').strip()
        sku = request.form.get('sku', '').strip() or None
        description = request.form.get('description', '').strip()

        if not name or not category:
            return jsonify({
                'error': 'Product name and category are required'
            }), 400

        price = float(request.form.get('price', 0))
        stock = int(request.form.get('stock', 0))

        if price < 0 or stock < 0:
            return jsonify({
                'error': 'Price and stock cannot be negative'
            }), 400

        features = admin_product_json(
            request.form.get('features'),
            []
        )

        specifications = admin_product_json(
            request.form.get('specifications'),
            {}
        )

        if not isinstance(features, (list, dict)):
            raise ValueError("Features must be a JSON list or object")

        if not isinstance(specifications, (list, dict)):
            raise ValueError(
                "Specifications must be a JSON list or object"
            )

        variants = parse_admin_variants(
            request.form.get('variants')
        )

        images = save_admin_product_images(
            request.files.getlist('images')
        )

        image_url = (
            images[0] if images
            else request.form.get('image_url', '').strip() or None
        )

        conn.start_transaction()

        cur.execute(
            """
            INSERT INTO products
                (
                    name, category, description, price, stock,
                    image_url, features, brand, sku, specifications
                )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                name,
                category,
                description,
                price,
                stock,
                image_url,
                json.dumps(features),
                brand or None,
                sku,
                json.dumps(specifications)
            )
        )

        product_id = cur.lastrowid

        for index, image_path in enumerate(images):
            cur.execute(
                """
                INSERT INTO product_images
                    (product_id, image_url, is_primary)
                VALUES (%s, %s, %s)
                """,
                (product_id, image_path, 1 if index == 0 else 0)
            )

        insert_admin_product_variants(
            cur, product_id, variants
        )

        conn.commit()

        return jsonify({
            'success': True,
            'message': 'Product added successfully',
            'product_id': product_id
        }), 201

    except ValueError as error:
        conn.rollback()
        return jsonify({'error': str(error)}), 400

    except mysql.connector.IntegrityError:
        conn.rollback()
        return jsonify({
            'error': 'This SKU already exists. Please use a unique SKU.'
        }), 409

    except Exception:
        conn.rollback()
        app.logger.exception('Admin product creation failed')

        return jsonify({
            'error': 'Could not add product. Please check the product details.'
        }), 500

    finally:
        cur.close()
        conn.close()

# UPDATE EXISTING PRODUCT
@app.route('/api/admin/products/<int:product_id>', methods=['PUT'])
@admin_required
def admin_update_product(product_id):

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        name = request.form.get('name', '').strip()
        category = request.form.get('category', '').strip()
        brand = request.form.get('brand', '').strip()
        sku = request.form.get('sku', '').strip() or None
        description = request.form.get('description', '').strip()

        if not name or not category:
            return jsonify({
                'error': 'Product name and category are required'
            }), 400

        price = float(request.form.get('price', 0))
        stock = int(request.form.get('stock', 0))

        if price < 0 or stock < 0:
            return jsonify({
                'error': 'Price and stock cannot be negative'
            }), 400

        features = admin_product_json(
            request.form.get('features'),
            []
        )

        specifications = admin_product_json(
            request.form.get('specifications'),
            {}
        )

        if not isinstance(features, (list, dict)):
            raise ValueError("Features must be a JSON list or object")

        if not isinstance(specifications, (list, dict)):
            raise ValueError(
                "Specifications must be a JSON list or object"
            )

        images = save_admin_product_images(
            request.files.getlist('images')
        )

        conn.start_transaction()

        cur.execute(
            """
            SELECT id, image_url
            FROM products
            WHERE id = %s
            FOR UPDATE
            """,
            (product_id,)
        )

        existing = cur.fetchone()

        if not existing:
            conn.rollback()
            return jsonify({'error': 'Product not found'}), 404

        image_url = (
            images[0] if images
            else existing['image_url']
        )

        cur.execute(
            """
            UPDATE products
            SET
                name = %s,
                category = %s,
                description = %s,
                price = %s,
                stock = %s,
                image_url = %s,
                features = %s,
                brand = %s,
                sku = %s,
                specifications = %s
            WHERE id = %s
            """,
            (
                name,
                category,
                description,
                price,
                stock,
                image_url,
                json.dumps(features),
                brand or None,
                sku,
                json.dumps(specifications),
                product_id
            )
        )

        # Newly uploaded images are added without removing old images.
        for index, image_path in enumerate(images):
            cur.execute(
                """
                INSERT INTO product_images
                    (product_id, image_url, is_primary)
                VALUES (%s, %s, %s)
                """,
                (product_id, image_path, 1 if index == 0 else 0)
            )

        conn.commit()

        return jsonify({
            'success': True,
            'message': 'Product updated successfully'
        })

    except ValueError as error:
        conn.rollback()
        return jsonify({'error': str(error)}), 400

    except mysql.connector.IntegrityError:
        conn.rollback()
        return jsonify({
            'error': 'This SKU already exists. Please use a unique SKU.'
        }), 409

    except Exception:
        conn.rollback()
        app.logger.exception('Admin product update failed')

        return jsonify({
            'error': 'Could not update product'
        }), 500

    finally:
        cur.close()
        conn.close()

# DELETE PRODUCT SAFELY
@app.route('/api/admin/products/<int:product_id>', methods=['DELETE'])
@admin_required
def admin_delete_product(product_id):

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        conn.start_transaction()

        cur.execute(
            """
            SELECT id
            FROM products
            WHERE id = %s
            FOR UPDATE
            """,
            (product_id,)
        )

        product = cur.fetchone()

        if not product:
            conn.rollback()
            return jsonify({'error': 'Product not found'}), 404

        # Do not delete products used by existing customers or orders.
        reference_checks = [
            ("cart_items", "product_id"),
            ("order_items", "product_id"),
            ("user_activity", "product_id")
        ]

        for table_name, column_name in reference_checks:
            cur.execute(
                f"SELECT COUNT(*) AS total FROM {table_name} "
                f"WHERE {column_name} = %s",
                (product_id,)
            )

            if cur.fetchone()['total'] > 0:
                conn.rollback()
                return jsonify({
                    'error': (
                        'This product is already referenced by customer '
                        'activity, cart items, or orders. It cannot be deleted.'
                    )
                }), 409

        cur.execute(
            """
            SELECT id
            FROM product_variants
            WHERE product_id = %s
            """,
            (product_id,)
        )

        variant_ids = [
            row['id'] for row in cur.fetchall()
        ]

        for variant_id in variant_ids:
            for table_name in ('cart_items', 'order_items'):
                cur.execute(
                    f"SELECT COUNT(*) AS total FROM {table_name} "
                    "WHERE variant_id = %s",
                    (variant_id,)
                )

                if cur.fetchone()['total'] > 0:
                    conn.rollback()
                    return jsonify({
                        'error': (
                            'A product variant is used in an existing '
                            'cart or order and cannot be deleted.'
                        )
                    }), 409

        cur.execute(
            "DELETE FROM product_images WHERE product_id = %s",
            (product_id,)
        )

        cur.execute(
            "DELETE FROM product_variants WHERE product_id = %s",
            (product_id,)
        )

        cur.execute(
            "DELETE FROM products WHERE id = %s",
            (product_id,)
        )

        conn.commit()

        return jsonify({
            'success': True,
            'message': 'Product deleted successfully'
        })

    except Exception:
        conn.rollback()
        app.logger.exception('Admin product deletion failed')

        return jsonify({
            'error': 'Could not delete product'
        }), 500

    finally:
        cur.close()
        conn.close()

# ==================================================
# WISHLIST PAGE
# ==================================================

@app.route("/wishlist")
def wishlist_page():
    if "user_id" not in session:
        return redirect("/")

    return render_template("wishlist.html")


# ==================================================
# GET USER WISHLIST
# ==================================================

@app.route("/api/wishlist", methods=["GET"])
@login_required
def get_wishlist():

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        cur.execute(
            """
            SELECT
                p.id,
                p.name,
                p.category,
                p.description,
                p.price,
                p.stock,
                p.image_url,
                w.created_at
            FROM wishlist w
            JOIN products p ON p.id = w.product_id
            WHERE w.user_id = %s
            ORDER BY w.id DESC
            """,
            (session["user_id"],)
        )

        products = cur.fetchall()

        return jsonify({
            "products": products
        })

    finally:
        cur.close()
        conn.close()


# ==================================================
# ADD PRODUCT TO WISHLIST
# ==================================================

@app.route("/api/wishlist", methods=["POST"])
@login_required
def add_to_wishlist():

    data = request.get_json(silent=True) or {}

    try:
        product_id = int(data.get("product_id"))

        if product_id < 1:
            raise ValueError

    except (ValueError, TypeError):
        return jsonify({
            "error": "Invalid product ID"
        }), 400

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        cur.execute(
            "SELECT id FROM products WHERE id = %s",
            (product_id,)
        )

        product = cur.fetchone()

        if not product:
            return jsonify({
                "error": "Product not found"
            }), 404

        cur.execute(
            """
            INSERT IGNORE INTO wishlist
                (user_id, product_id)
            VALUES (%s, %s)
            """,
            (session["user_id"], product_id)
        )

        conn.commit()

        if cur.rowcount == 0:
            return jsonify({
                "message": "Product already in wishlist"
            })

        return jsonify({
            "message": "Product added to wishlist"
        }), 201

    finally:
        cur.close()
        conn.close()


# ==================================================
# REMOVE PRODUCT FROM WISHLIST
# ==================================================

@app.route("/api/wishlist/<int:product_id>", methods=["DELETE"])
@login_required
def remove_from_wishlist(product_id):

    conn = get_db()
    cur = conn.cursor()

    try:
        cur.execute(
            """
            DELETE FROM wishlist
            WHERE user_id = %s AND product_id = %s
            """,
            (session["user_id"], product_id)
        )

        conn.commit()

        return jsonify({
            "message": "Product removed from wishlist"
        })

    finally:
        cur.close()
        conn.close()

# ==================================================
# PRODUCT REVIEWS & RATINGS
# ==================================================

@app.route('/product/<int:product_id>/reviews')
def product_reviews_page(product_id):

    if 'user_id' not in session:
        return redirect(url_for('login_page'))

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        cur.execute("""
            SELECT id, name, category, price, image_url
            FROM products
            WHERE id = %s
        """, (product_id,))

        product = cur.fetchone()

        if not product:
            return "Product not found", 404

        cur.execute("""
            SELECT r.id, r.rating, r.review_text,
                   r.created_at, u.name AS customer_name
            FROM product_reviews r
            JOIN users u ON u.id = r.user_id
            WHERE r.product_id = %s
            ORDER BY r.created_at DESC
        """, (product_id,))

        reviews = cur.fetchall()

        cur.execute("""
            SELECT COUNT(*) AS total_reviews,
                   COALESCE(AVG(rating), 0) AS average_rating
            FROM product_reviews
            WHERE product_id = %s
        """, (product_id,))

        summary = cur.fetchone()
        summary['average_rating'] = round(
            float(summary['average_rating']), 1
        )

        return render_template(
            'reviews.html',
            product=product,
            reviews=reviews,
            summary=summary
        )

    finally:
        cur.close()
        conn.close()


@app.route('/api/products/<int:product_id>/reviews', methods=['POST'])
@login_required
def add_product_review(product_id):

    data = request.get_json(silent=True) or {}

    try:
        rating = int(data.get('rating'))
    except (TypeError, ValueError):
        return jsonify({'error': 'Please select a rating'}), 400

    review_text = str(data.get('review_text', '')).strip()

    if rating < 1 or rating > 5:
        return jsonify({'error': 'Rating must be between 1 and 5'}), 400

    if len(review_text) < 5:
        return jsonify({'error': 'Write at least 5 characters'}), 400

    if len(review_text) > 1000:
        return jsonify({'error': 'Maximum 1000 characters allowed'}), 400

    conn = get_db()
    cur = conn.cursor()

    try:
        cur.execute(
            "SELECT id FROM products WHERE id = %s",
            (product_id,)
        )

        if not cur.fetchone():
            return jsonify({'error': 'Product not found'}), 404

        cur.execute("""
            INSERT INTO product_reviews
                (user_id, product_id, rating, review_text)
            VALUES (%s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                rating = VALUES(rating),
                review_text = VALUES(review_text),
                updated_at = CURRENT_TIMESTAMP
        """, (
            session['user_id'],
            product_id,
            rating,
            review_text
        ))

        conn.commit()

        return jsonify({
            'success': True,
            'message': 'Your review has been saved successfully!'
        }), 201

    finally:
        cur.close()
        conn.close()


# ==================================================
# ADMIN REVIEW MANAGEMENT
# ==================================================

@app.route('/admin/reviews')
def admin_reviews_page():

    if 'user_id' not in session:
        return redirect(url_for('login_page'))

    if session.get('user_role') != 'admin':
        return redirect(url_for('home'))

    return render_template('admin_reviews.html')


@app.route('/api/admin/reviews')
@admin_required
def admin_get_reviews():

    conn = get_db()
    cur = conn.cursor(dictionary=True)

    try:
        cur.execute("""
            SELECT r.id, r.rating, r.review_text, r.created_at,
                   p.name AS product_name,
                   u.name AS customer_name,
                   u.email AS customer_email
            FROM product_reviews r
            JOIN products p ON p.id = r.product_id
            JOIN users u ON u.id = r.user_id
            ORDER BY r.created_at DESC
        """)

        return jsonify(cur.fetchall())

    finally:
        cur.close()
        conn.close()


@app.route('/api/admin/reviews/<int:review_id>', methods=['DELETE'])
@admin_required
def admin_delete_review(review_id):

    conn = get_db()
    cur = conn.cursor()

    try:
        cur.execute(
            "DELETE FROM product_reviews WHERE id = %s",
            (review_id,)
        )

        conn.commit()

        if cur.rowcount == 0:
            return jsonify({'error': 'Review not found'}), 404

        return jsonify({
            'success': True,
            'message': 'Review deleted successfully'
        })

    finally:
        cur.close()
        conn.close()


# ================= INVENTORY MANAGEMENT =================

@app.route("/api/admin/inventory", methods=["GET"])
def get_admin_inventory():
    if "user_id" not in session:
        return jsonify({"success": False, "message": "Please login"}), 401

    if session.get("role") != "admin":
        return jsonify({"success": False, "message": "Admin access required"}), 403

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT id, name, category, price, stock, sku
            FROM products
            ORDER BY stock ASC, name ASC
        """)

        products = cursor.fetchall()

        for product in products:
            stock = product["stock"] or 0

            if stock == 0:
                product["stock_status"] = "Out of Stock"
            elif stock <= 5:
                product["stock_status"] = "Low Stock"
            else:
                product["stock_status"] = "In Stock"

        return jsonify({
            "success": True,
            "products": products,
            "total_products": len(products),
            "low_stock": sum(1 for p in products if 0 < (p["stock"] or 0) <= 5),
            "out_of_stock": sum(1 for p in products if (p["stock"] or 0) == 0)
        })

    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500

    finally:
        cursor.close()
        conn.close()


@app.route("/api/admin/inventory/<int:product_id>", methods=["POST"])
def update_admin_inventory(product_id):
    if "user_id" not in session:
        return jsonify({"success": False, "message": "Please login"}), 401

    if session.get("role") != "admin":
        return jsonify({"success": False, "message": "Admin access required"}), 403

    data = request.get_json(silent=True) or {}

    try:
        new_stock = int(data.get("stock", -1))
        if new_stock < 0:
            return jsonify({
                "success": False,
                "message": "Stock cannot be negative"
            }), 400
    except (TypeError, ValueError):
        return jsonify({
            "success": False,
            "message": "Enter a valid stock quantity"
        }), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        cursor.execute(
            "UPDATE products SET stock = %s WHERE id = %s",
            (new_stock, product_id)
        )

        if cursor.rowcount == 0:
            conn.rollback()
            return jsonify({
                "success": False,
                "message": "Product not found"
            }), 404

        conn.commit()

        return jsonify({
            "success": True,
            "message": "Stock updated successfully"
        })

    except Exception as e:
        conn.rollback()
        return jsonify({"success": False, "message": str(e)}), 500

    finally:
        cursor.close()
        conn.close()




# ================= GEMINI AI SHOPPING ASSISTANT =================

@app.route("/api/ai/chat", methods=["POST"])
def ai_shopping_chat():

    data = request.get_json(silent=True) or {}
    message = str(data.get("message") or "").strip()

    if not message:
        return jsonify({
            "success": False,
            "message": "Please enter a message."
        }), 400

    if len(message) > 2000:
        return jsonify({
            "success": False,
            "message": "Message is too long."
        }), 400

    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        return jsonify({
            "success": False,
            "message": "Gemini API key is not configured."
        }), 500

    conn = None
    cursor = None

    try:
        # Fetch actual products from MySQL
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                id,
                name,
                category,
                description,
                price,
                stock,
                brand,
                sku,
                features,
                specifications
            FROM products
            ORDER BY id DESC
            LIMIT 100
        """)

        products = cursor.fetchall()

        # Convert MySQL JSON fields and Decimal values
        for product in products:
            product["price"] = float(product["price"] or 0)

            for field in ["features", "specifications"]:
                value = product.get(field)

                if isinstance(value, str):
                    try:
                        product[field] = json.loads(value)
                    except (ValueError, TypeError):
                        product[field] = value

        client = genai.Client(api_key=api_key)

        prompt = f"""
You are SmartShop AI, the personal shopping assistant
for the SmartShop e-commerce website.

CUSTOMER MESSAGE:
{message}

LIVE PRODUCTS FROM SMARTSHOP MYSQL DATABASE:
{json.dumps(products, ensure_ascii=False, default=str)}

YOUR RULES:

1. Recommend products ONLY from the provided database.
2. Always use actual product names and prices.
3. Check stock before recommending a product.
4. Never recommend products with zero stock as available.
5. Respect the customer's budget.
6. Compare products using their actual features and specifications.
7. Mention product brand and category when available.
8. If no matching product exists, clearly say so.
9. Never invent discounts, prices, stock or product details.
10. If the customer asks something unrelated to shopping,
    answer politely.
11. Reply in the same language as the customer.
12. Keep answers friendly, clear and easy to understand.

IMPORTANT:
You can recommend products from the database, but you cannot
place orders, cancel orders or modify customer accounts.
"""

        response = client.interactions.create(
            model="gemini-3.8-flash",
            input=prompt
        )

        reply = response.output_text

        if not reply:
            reply = "Sorry, I could not generate a response. Please try again."

        return jsonify({
            "success": True,
            "reply": reply
        })

    except Exception:
        app.logger.exception("Gemini product recommendation error")

        return jsonify({
            "success": False,
            "message": "AI assistant is temporarily unavailable. Please try again."
        }), 500

    finally:
        if cursor:
            cursor.close()

        if conn:
            conn.close()





# ================= FLASH SALE API =================

@app.route("/api/flash-sales", methods=["GET"])
def get_flash_sales():

    conn = None
    cursor = None

    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                fs.id AS sale_id,
                p.id AS product_id,
                p.name,
                p.category,
                p.brand,
                p.description,
                p.image_url,
                p.price AS original_price,
                p.stock,
                fs.discount_percentage,
                ROUND(
                    p.price * (1 - fs.discount_percentage / 100),
                    2
                ) AS sale_price,
                fs.start_time,
                fs.end_time

            FROM flash_sales fs

            INNER JOIN products p
                ON p.id = fs.product_id

            WHERE fs.is_active = 1
              AND fs.start_time <= NOW()
              AND fs.end_time > NOW()
              AND p.stock > 0

            ORDER BY fs.end_time ASC
        """)

        sales = cursor.fetchall()

        for sale in sales:
            sale["original_price"] = float(sale["original_price"])
            sale["sale_price"] = float(sale["sale_price"])
            sale["discount_percentage"] = float(
                sale["discount_percentage"]
            )

            if sale["start_time"]:
                sale["start_time"] = sale["start_time"].isoformat()

            if sale["end_time"]:
                sale["end_time"] = sale["end_time"].isoformat()

        return jsonify({
            "success": True,
            "flash_sales": sales
        })

    except Exception:
        app.logger.exception("Flash sale API error")

        return jsonify({
            "success": False,
            "message": "Unable to load flash sales."
        }), 500

    finally:
        if cursor:
            cursor.close()

        if conn:
            conn.close()


# ==========================================
# ADMIN FLASH SALE API
# ==========================================

def check_flash_sale_admin():
    return session.get("user_role") == "admin"


@app.route("/api/admin/flash-sales", methods=["GET"])
def admin_get_flash_sales():

    if not check_flash_sale_admin():
        return jsonify({"success": False, "message": "Unauthorized"}), 403

    conn = None
    cursor = None

    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                fs.id,
                fs.product_id,
                p.name AS product_name,
                p.price AS original_price,
                fs.discount_percentage,
                ROUND(
                    p.price * (1 - fs.discount_percentage / 100),
                    2
                ) AS sale_price,
                fs.start_time,
                fs.end_time,
                fs.is_active
            FROM flash_sales fs
            JOIN products p ON p.id = fs.product_id
            ORDER BY fs.id DESC
        """)

        sales = cursor.fetchall()

        for sale in sales:
            sale["original_price"] = float(sale["original_price"])
            sale["discount_percentage"] = float(
                sale["discount_percentage"]
            )
            sale["sale_price"] = float(sale["sale_price"])

            if sale["start_time"]:
                sale["start_time"] = sale["start_time"].strftime(
                    "%Y-%m-%d %H:%M:%S"
                )

            if sale["end_time"]:
                sale["end_time"] = sale["end_time"].strftime(
                    "%Y-%m-%d %H:%M:%S"
                )

            sale["is_active"] = int(sale["is_active"])

        return jsonify({"success": True, "flash_sales": sales})

    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500

    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


@app.route("/api/admin/flash-sales", methods=["POST"])
def admin_create_flash_sale():

    if not check_flash_sale_admin():
        return jsonify({"success": False, "message": "Unauthorized"}), 403

    data = request.get_json(silent=True) or {}

    try:
        product_id = int(data.get("product_id"))
        discount = float(data.get("discount_percentage"))
        start_time = data.get("start_time")
        end_time = data.get("end_time")

        if not 0 < discount < 100:
            return jsonify({
                "success": False,
                "message": "Discount must be between 1 and 99."
            }), 400

        if not start_time or not end_time:
            return jsonify({
                "success": False,
                "message": "Start and end time are required."
            }), 400

        conn = get_db()
        cursor = conn.cursor()

        cursor.execute(
            "SELECT id FROM products WHERE id = %s",
            (product_id,)
        )

        if not cursor.fetchone():
            return jsonify({
                "success": False,
                "message": "Product not found."
            }), 404

        cursor.execute("""
            INSERT INTO flash_sales
            (product_id, discount_percentage, start_time, end_time, is_active)
            VALUES (%s, %s, %s, %s, 1)
        """, (product_id, discount, start_time, end_time))

        conn.commit()

        return jsonify({
            "success": True,
            "message": "Flash sale created successfully!"
        })

    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500

    finally:
        if "cursor" in locals():
            cursor.close()
        if "conn" in locals():
            conn.close()


@app.route("/api/admin/flash-sales/<int:sale_id>", methods=["PUT"])
def admin_update_flash_sale(sale_id):

    if not check_flash_sale_admin():
        return jsonify({"success": False, "message": "Unauthorized"}), 403

    data = request.get_json(silent=True) or {}

    try:
        product_id = int(data.get("product_id"))
        discount = float(data.get("discount_percentage"))
        start_time = data.get("start_time")
        end_time = data.get("end_time")

        if not 0 < discount < 100:
            return jsonify({
                "success": False,
                "message": "Discount must be between 1 and 99."
            }), 400

        if not start_time or not end_time:
            return jsonify({
                "success": False,
                "message": "Start and end time are required."
            }), 400

        conn = get_db()
        cursor = conn.cursor()

        cursor.execute(
            "SELECT id FROM products WHERE id = %s",
            (product_id,)
        )

        if not cursor.fetchone():
            return jsonify({
                "success": False,
                "message": "Product not found."
            }), 404

        cursor.execute("""
            UPDATE flash_sales
            SET product_id = %s,
                discount_percentage = %s,
                start_time = %s,
                end_time = %s
            WHERE id = %s
        """, (
            product_id,
            discount,
            start_time,
            end_time,
            sale_id
        ))

        if cursor.rowcount == 0:
            cursor.execute(
                "SELECT id FROM flash_sales WHERE id = %s",
                (sale_id,)
            )

            if not cursor.fetchone():
                return jsonify({
                    "success": False,
                    "message": "Flash sale not found."
                }), 404

        conn.commit()

        return jsonify({
            "success": True,
            "message": "Flash sale updated successfully!"
        })

    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500

    finally:
        if "cursor" in locals():
            cursor.close()
        if "conn" in locals():
            conn.close()


@app.route(
    "/api/admin/flash-sales/<int:sale_id>/status",
    methods=["POST"]
)
def admin_change_flash_sale_status(sale_id):

    if not check_flash_sale_admin():
        return jsonify({"success": False, "message": "Unauthorized"}), 403

    data = request.get_json(silent=True) or {}
    status = data.get("is_active")

    if not isinstance(status, bool):
        return jsonify({
            "success": False,
            "message": "Invalid status."
        }), 400

    try:
        conn = get_db()
        cursor = conn.cursor()

        cursor.execute("""
            UPDATE flash_sales
            SET is_active = %s
            WHERE id = %s
        """, (1 if status else 0, sale_id))

        if cursor.rowcount == 0:
            cursor.execute(
                "SELECT id FROM flash_sales WHERE id = %s",
                (sale_id,)
            )

            if not cursor.fetchone():
                return jsonify({
                    "success": False,
                    "message": "Flash sale not found."
                }), 404

        conn.commit()

        return jsonify({
            "success": True,
            "message": "Flash sale status updated."
        })

    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500

    finally:
        if "cursor" in locals():
            cursor.close()
        if "conn" in locals():
            conn.close()


@app.route("/api/admin/flash-sales/<int:sale_id>", methods=["DELETE"])
def admin_delete_flash_sale(sale_id):

    if not check_flash_sale_admin():
        return jsonify({"success": False, "message": "Unauthorized"}), 403

    try:
        conn = get_db()
        cursor = conn.cursor()

        cursor.execute(
            "DELETE FROM flash_sales WHERE id = %s",
            (sale_id,)
        )

        if cursor.rowcount == 0:
            return jsonify({
                "success": False,
                "message": "Flash sale not found."
            }), 404

        conn.commit()

        return jsonify({
            "success": True,
            "message": "Flash sale deleted successfully!"
        })

    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500

    finally:
        if "cursor" in locals():
            cursor.close()
        if "conn" in locals():
            conn.close()

if __name__ == '__main__':
    app.run(debug=True)