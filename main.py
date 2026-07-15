from flask import Flask, jsonify, render_template, request, session, redirect, url_for
from flask_cors import CORS
import mysql.connector

app = Flask(__name__)
CORS(app)

app.secret_key = 'bisma_cravemart_secure_key'

def get_db_connection():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="bisma123@", 
        database="grocery_store"
    )

@app.route('/')
def home():
    # Only change: retrieve user_name from session to show in navbar
    user_name = session.get('user_name')
    return render_template('index.html', user_name=user_name)

@app.route('/admin')
def admin_page():
    return render_template('admin.html')

@app.route('/billing')
def billing_page():
    return render_template('billing.html')    

@app.route('/get_categories', methods=['GET'])
def get_categories():
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute("SELECT * FROM categories")
        categories = cursor.fetchall()
        return jsonify(categories)
    except Exception as e:
        return jsonify({"message": str(e)}), 500
    finally:
        cursor.close()
        db.close()

@app.route('/products', methods=['GET'])
def get_products():
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    query = """
        SELECT p.product_id, p.name, p.price, p.stock_quantity, 
                c.category_name, s.supplier_name, p.image_url 
        FROM products p
        JOIN categories c ON p.category_id = c.category_id
        LEFT JOIN suppliers s ON c.supplier_id = s.supplier_id
    """
    cursor.execute(query)
    products = cursor.fetchall()
    cursor.close()
    db.close()
    return jsonify(products) 

@app.route('/add_product', methods=['POST'])
def add_product():
    data = request.json
    db = get_db_connection()
    cursor = db.cursor()
    try:
        query = "INSERT INTO products (name, price, stock_quantity, category_id, image_url) VALUES (%s, %s, %s, %s, %s)"
        cursor.execute(query, (data['name'], data['price'], data['stock'], data['category_id'], data['image_url']))
        db.commit()
        return jsonify({"message": "Product added successfully!"}), 201
    except Exception as e:
        return jsonify({"message": str(e)}), 500
    finally:
        cursor.close()
        db.close()

@app.route('/update_product/<int:id>', methods=['POST'])
def update_product(id):
    data = request.json
    db = get_db_connection()
    cursor = db.cursor()
    try:
        query = "UPDATE products SET price = %s, stock_quantity = %s WHERE product_id = %s"
        cursor.execute(query, (data['price'], data['stock'], id))
        db.commit()
        return jsonify({"message": "Product updated successfully!"}), 200
    except Exception as e:
        return jsonify({"message": str(e)}), 500
    finally:
        cursor.close()
        db.close()

@app.route('/delete_product/<int:id>', methods=['POST'])
def delete_product(id):
    db = get_db_connection()
    cursor = db.cursor()
    try:
        cursor.execute("DELETE FROM order_details WHERE product_id = %s", (id,))
        cursor.execute("DELETE FROM products WHERE product_id = %s", (id,))
        db.commit()
        return jsonify({"message": "Deleted successfully"}), 200
    except Exception as e:
        db.rollback()
        return jsonify({"message": str(e)}), 500
    finally:
        cursor.close()
        db.close()

@app.route('/checkout', methods=['POST'])
def checkout():
    data = request.json
    cart_items = data.get('cart', [])
    
    calculated_total = 0.0
    customer_id = session.get('user_id', 1) 
    db = get_db_connection()
    cursor = db.cursor(dictionary=True) # Changed to dictionary for easier stock checks
    
    try:
        db.start_transaction()
        
        # 1. STOCK VALIDATION CHECK
        for item in cart_items:
            p_id = item.get('id')
            requested_qty = int(item.get('quantity', 1))
            
            # Check current stock in DB
            cursor.execute("SELECT name, stock_quantity FROM products WHERE product_id = %s", (p_id,))
            product = cursor.fetchone()
            
            if not product:
                return jsonify({"message": f"Product ID {p_id} not found."}), 404
            
            if product['stock_quantity'] < requested_qty:
                # If stock is insufficient, rollback and tell the user
                db.rollback()
                return jsonify({
                    "message": f"Sorry! Only {product['stock_quantity']} units of '{product['name']}' are left in stock."
                }), 400
            
            # Calculate total if stock is okay
            calculated_total += float(item.get('price', 0)) * requested_qty

        # 2. Ensure guest exists
        cursor.execute("INSERT IGNORE INTO customers (customer_id, name) VALUES (1, 'Guest User')")
        
        # 3. Insert Order
        order_query = "INSERT INTO orders (customer_id, total_price, order_date) VALUES (%s, %s, NOW())"
        cursor.execute(order_query, (customer_id, calculated_total))
        order_id = cursor.lastrowid
        
        # 4. Insert Details and Update Stock
        for item in cart_items:
            p_id = item.get('id')
            qty = int(item.get('quantity', 1))
            u_price = float(item.get('price', 0))
            
            cursor.execute("""
                INSERT INTO order_details (order_id, product_id, quantity, unit_price) 
                VALUES (%s, %s, %s, %s)
            """, (order_id, p_id, qty, u_price))
            
            # Subtract from stock (we already know it's safe because of Step 1)
            cursor.execute("UPDATE products SET stock_quantity = stock_quantity - %s WHERE product_id = %s", 
                           (qty, p_id))
        
        db.commit()
        return jsonify({"message": "Success", "order_id": order_id}), 200

    except Exception as e:
        db.rollback()
        print(f"CRITICAL DATABASE ERROR: {str(e)}")
        return jsonify({"message": f"Database Error: {str(e)}"}), 500
    finally:
        cursor.close()
        db.close()

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'GET':
        return render_template('signup.html')
    
    data = request.json
    name = data.get('name')
    email = data.get('email')
    password = data.get('password')
    phone = data.get('phone_no') # Capturing phone number from frontend JSON

    db = get_db_connection()
    cursor = db.cursor()
    
    try:
        # Query updated to include phone_no only
        query = "INSERT INTO customers (name, email, password, phone_no) VALUES (%s, %s, %s, %s)"
        cursor.execute(query, (name, email, password, phone))
        db.commit()
        return jsonify({"status": "success", "message": "Account created successfully!"}), 201
    except Exception as e:
        print(f"Error: {e}") 
        return jsonify({"status": "error", "message": "This email is already registered."}), 400
    finally:
        cursor.close()
        db.close()     

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'GET':
        return render_template('login.html')
    data = request.json
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    query = "SELECT * FROM customers WHERE email = %s AND password = %s"
    cursor.execute(query, (data['email'], data['password']))
    user = cursor.fetchone()
    cursor.close()
    db.close()
    if user:
        session['user_id'] = user['customer_id']
        session['user_name'] = user['name'] # Correctly setting the name
        return jsonify({"status": "success", "user_name": user['name']}), 200
    else:
        return jsonify({"status": "error", "message": "Wrong email or password"}), 401         

@app.route('/get_customers', methods=['GET'])
def get_customers():
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM customers")
    customers = cursor.fetchall()
    cursor.close()
    db.close()
    return jsonify(customers)

@app.route('/get_orders')
def get_orders():
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT order_id, order_date, total_price FROM orders ORDER BY order_date DESC")
    orders = cursor.fetchall()
    cursor.close()
    db.close()
    return jsonify(orders)

@app.route('/logout')
def logout():
    session.clear() 
    return redirect(url_for('home'))

@app.route('/add_supplier', methods=['POST'])
def add_supplier():
    data = request.json
    db = get_db_connection()
    cursor = db.cursor()
    try:
        query = "INSERT INTO suppliers (supplier_name, contact_no) VALUES (%s, %s)"
        cursor.execute(query, (data['name'], data['contact']))
        db.commit()
        return jsonify({"message": "Supplier added successfully!"}), 201
    finally:
        cursor.close()
        db.close()

@app.route('/get_suppliers', methods=['GET'])
def get_suppliers():
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    cursor.execute("SELECT * FROM suppliers")
    suppliers = cursor.fetchall()
    cursor.close()
    db.close()
    return jsonify(suppliers)

@app.route('/admin_stats')
def admin_stats():
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    try:
        cursor.execute("SELECT SUM(total_price) as total_sales FROM orders")
        sales_result = cursor.fetchone()
        total_sales = sales_result['total_sales'] if sales_result['total_sales'] else 0

        cursor.execute("SELECT COUNT(*) as low_stock_count FROM products WHERE stock_quantity < 10")
        low_stock_result = cursor.fetchone()
        low_stock = low_stock_result['low_stock_count']

        cursor.execute("SELECT COUNT(*) as total_orders FROM orders")
        order_count = cursor.fetchone()['total_orders']

        return jsonify({
            "total_sales": float(total_sales),
            "low_stock": low_stock,
            "total_orders": order_count
        })
    finally:
        cursor.close()
        db.close()

@app.route('/get_order_items/<int:order_id>')
def get_order_items(order_id):
    db = get_db_connection()
    cursor = db.cursor(dictionary=True)
    try:
        query = """
            SELECT p.name, od.quantity, od.unit_price as price 
            FROM order_details od 
            JOIN products p ON od.product_id = p.product_id 
            WHERE od.order_id = %s
        """
        cursor.execute(query, (order_id,))
        items = cursor.fetchall()
        return jsonify(items)
    finally:
        cursor.close()
        db.close()

if __name__ == '__main__':
    app.run(debug=True)