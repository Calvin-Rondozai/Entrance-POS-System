import sqlite3
from tkinter import *
from tkinter import ttk, messagebox, filedialog
from datetime import datetime
import win32print
from escpos.printer import Dummy
import pandas as pd
import os

# ================= DATABASE =================
conn = sqlite3.connect("inventory.db")
cur = conn.cursor()

cur.execute(
    """
    CREATE TABLE IF NOT EXISTS inventory (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        price REAL,
        quantity INTEGER,
        category TEXT
    )
    """
)

# Add category column if it doesn't exist (for migration)
try:
    cur.execute("ALTER TABLE inventory ADD COLUMN category TEXT")
    cur.execute("UPDATE inventory SET category = 'General' WHERE category IS NULL")
    conn.commit()
except sqlite3.OperationalError:
    pass  # Column already exists

cur.execute(
    """
    CREATE TABLE IF NOT EXISTS receipts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ticket_number INTEGER,
        date_time TEXT,
        total REAL
    )
    """
)

# Add items column if it doesn't exist (for migration)
try:
    cur.execute("ALTER TABLE receipts ADD COLUMN items TEXT")
    conn.commit()
except sqlite3.OperationalError:
    pass  # Column already exists

cur.execute(
    """
    CREATE TABLE IF NOT EXISTS settings (
        id INTEGER PRIMARY KEY,
        printer_name TEXT,
        company_name TEXT,
        address TEXT,
        email TEXT,
        admin_username TEXT,
        admin_password TEXT
    )
    """
)

cur.execute(
    """
    CREATE TABLE IF NOT EXISTS out_of_stock (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        original_id INTEGER,
        name TEXT,
        price REAL,
        category TEXT,
        date_out TEXT
    )
    """
)

cur.execute(
    """
    CREATE TABLE IF NOT EXISTS cashiers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT,
        username TEXT UNIQUE,
        password TEXT,
        date_created TEXT
    )
    """
)

# Initialize default settings if not exists
cur.execute("SELECT COUNT(*) FROM settings")
if cur.fetchone()[0] == 0:
    cur.execute(
        """
        INSERT INTO settings (id, printer_name, company_name, address, email, admin_username, admin_password)
        VALUES (1, 'EPSON TM-T20II Receipt5', 'Entracte Solutions', 
                '1548 Platinum Park, Zvishavane', 'bookings@wakefieldlodges.co.zw', 'admin', 'admin123')
        """
    )
else:
    # Add admin_username column if it doesn't exist (for migration)
    try:
        cur.execute("ALTER TABLE settings ADD COLUMN admin_username TEXT")
        cur.execute("UPDATE settings SET admin_username = 'admin' WHERE id = 1")
        conn.commit()
    except sqlite3.OperationalError:
        pass  # Column already exists

    # Add admin_password column if it doesn't exist (for migration)
    try:
        cur.execute("ALTER TABLE settings ADD COLUMN admin_password TEXT")
        cur.execute("UPDATE settings SET admin_password = 'admin123' WHERE id = 1")
        conn.commit()
    except sqlite3.OperationalError:
        pass  # Column already exists

conn.commit()


# Load settings
def load_settings():
    cur.execute(
        "SELECT printer_name, company_name, address, email, admin_username, admin_password FROM settings WHERE id = 1"
    )
    return cur.fetchone()


PRINTER_NAME, COMPANY_NAME, ADDRESS, EMAIL, ADMIN_USERNAME, ADMIN_PASSWORD = (
    load_settings()
)

# Color scheme
BG_COLOR = "#F5F5F5"
SIDEBAR_COLOR = "#2C3E50"
ACCENT_COLOR = "#3498DB"
SUCCESS_COLOR = "#27AE60"
DANGER_COLOR = "#E74C3C"
TEXT_DARK = "#2C3E50"
TEXT_LIGHT = "#ECF0F1"
CARD_BG = "#FFFFFF"


# ================= PRINTER =================
def print_raw(data: bytes):
    global PRINTER_NAME
    PRINTER_NAME, _, _, _, _, _ = load_settings()
    try:
        hPrinter = win32print.OpenPrinter(PRINTER_NAME)
        try:
            win32print.StartDocPrinter(hPrinter, 1, ("Receipt", None, "RAW"))
            win32print.StartPagePrinter(hPrinter)
            win32print.WritePrinter(hPrinter, data)
            win32print.EndPagePrinter(hPrinter)
            win32print.EndDocPrinter(hPrinter)
        finally:
            win32print.ClosePrinter(hPrinter)
    except Exception as e:
        messagebox.showerror("Printer Error", f"Failed to print: {str(e)}")


# ================= MAIN USER GUI =================
root = Tk()
root.title("Point of Sale System")
root.geometry("1400x800")
root.configure(bg=BG_COLOR)
root.resizable(False, False)

cart = []
admin_window = None
settings_window = None


# ================= CUSTOM WIDGETS =================
class ModernButton(Canvas):
    def __init__(self, parent, text, command, bg_color, fg_color, width=120, height=40):
        super().__init__(
            parent, width=width, height=height, bg=parent["bg"], highlightthickness=0
        )
        self.command = command
        self.bg_color = bg_color
        self.fg_color = fg_color
        self.width = width
        self.height = height

        self.rect = self.create_rectangle(
            0, 0, width, height, fill=bg_color, outline="", tags="button"
        )
        self.text = self.create_text(
            width / 2,
            height / 2,
            text=text,
            fill=fg_color,
            font=("Segoe UI", 11, "bold"),
            tags="button",
        )

        self.bind("<Button-1>", self.on_click)
        self.bind("<Enter>", self.on_enter)
        self.bind("<Leave>", self.on_leave)

    def on_click(self, event):
        self.command()

    def on_enter(self, event):
        self.itemconfig(self.rect, fill=self._darken_color(self.bg_color))

    def on_leave(self, event):
        self.itemconfig(self.rect, fill=self.bg_color)

    def _darken_color(self, color):
        color = color.lstrip("#")
        rgb = tuple(int(color[i : i + 2], 16) for i in (0, 2, 4))
        darker = tuple(max(0, int(c * 0.85)) for c in rgb)
        return f"#{darker[0]:02x}{darker[1]:02x}{darker[2]:02x}"


# ================= USER FUNCTIONS =================
def load_pos_inventory():
    """Load inventory for POS display (customer-facing, with categories)"""
    for item in items_tree.get_children():
        items_tree.delete(item)

    cur.execute(
        "SELECT id, name, price, quantity, category FROM inventory WHERE quantity > 0 ORDER BY category, name"
    )
    for id, n, p, q, cat in cur.fetchall():
        items_tree.insert(
            "", END, values=(id, n, f"${p:.2f}", q, cat or "General"), tags=("item",)
        )

    items_tree.tag_configure("item", font=("Segoe UI", 10))


def add_to_cart():
    selected = items_tree.selection()
    if not selected:
        messagebox.showwarning("Selection", "Please select an item")
        return

    item = items_tree.item(selected[0])
    values = item["values"]
    item_id = values[0]
    name = values[1]
    price = float(values[2].replace("$", ""))
    stock = int(values[3])

    if stock <= 0:
        messagebox.showwarning("Out of Stock", f"{name} is out of stock")
        return

    count_in_cart = sum(1 for id, _, _ in cart if id == item_id)

    if count_in_cart >= stock:
        messagebox.showwarning("Insufficient Stock", f"Only {stock} available in stock")
        return

    cart.append((item_id, name, price))
    cart_tree.insert("", END, values=(name, f"${price:.2f}"), tags=("cart_item",))
    cart_tree.tag_configure("cart_item", font=("Segoe UI", 10))
    update_total()


def remove_from_cart():
    selected = cart_tree.selection()
    if not selected:
        return

    index = cart_tree.index(selected[0])
    cart.pop(index)
    cart_tree.delete(selected[0])
    update_total()


def clear_cart():
    if not cart:
        return

    if messagebox.askyesno("Clear Cart", "Are you sure you want to clear the cart?"):
        cart.clear()
        for item in cart_tree.get_children():
            cart_tree.delete(item)
        update_total()


def update_total():
    total = sum(p for _, _, p in cart)
    total_label.config(text=f"${total:.2f}")


def get_next_ticket_number():
    cur.execute("SELECT MAX(ticket_number) FROM receipts")
    result = cur.fetchone()[0]
    return 1 if result is None else result + 1


def move_to_out_of_stock(item_id):
    """Move item from inventory to out of stock table"""
    try:
        # Get item details
        cur.execute(
            "SELECT name, price, category FROM inventory WHERE id = ?", (item_id,)
        )
        item = cur.fetchone()

        if item:
            name, price, category = item
            date_out = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            # Insert into out_of_stock
            cur.execute(
                "INSERT INTO out_of_stock (original_id, name, price, category, date_out) VALUES (?, ?, ?, ?, ?)",
                (item_id, name, price, category or "General", date_out),
            )

            # Delete from inventory
            cur.execute("DELETE FROM inventory WHERE id = ?", (item_id,))

            conn.commit()
            return True
    except Exception as e:
        print(f"Error moving item to out of stock: {e}")
        return False


def check_and_move_out_of_stock():
    """Check inventory for zero quantity items and move them to out of stock"""
    cur.execute("SELECT id FROM inventory WHERE quantity <= 0")
    zero_items = cur.fetchall()

    for (item_id,) in zero_items:
        move_to_out_of_stock(item_id)

    if zero_items:
        # Refresh displays
        if admin_window is not None and admin_window.winfo_exists():
            admin_load_inventory()
            if hasattr(admin_window, "out_of_stock_tree"):
                admin_load_out_of_stock()
        load_pos_inventory()


def print_receipt():
    if not cart:
        messagebox.showwarning("Empty Cart", "Please add items to cart")
        return

    ticket_number = get_next_ticket_number()
    _, company_name, address, email, _, _ = load_settings()

    p = Dummy()

    # Print logo if it exists
    try:
        from PIL import Image
        import os

        # Check if logo exists in the same directory as the script
        script_dir = (
            os.path.dirname(os.path.abspath(__file__))
            if "__file__" in globals()
            else os.getcwd()
        )
        logo_path = os.path.join(script_dir, "icon.jpg")

        if os.path.exists(logo_path):
            # Open and process image for thermal printer
            logo = Image.open(logo_path)

            # Convert to RGB first (in case it's in a different mode)
            logo = logo.convert("RGB")

            # Resize to fit 80mm paper (384 pixels width is optimal for EPSON TM-T20II)
            max_width = 384
            ratio = max_width / logo.width
            new_height = int(logo.height * ratio)
            logo = logo.resize((max_width, new_height), Image.LANCZOS)

            # Convert to 1-bit black and white for better thermal printing
            logo = logo.convert("1")

            # Center and print the logo
            p.set(align="center")
            p.image(logo)
            p.text("\n\n")
    except Exception as e:
        # If logo fails to load, just continue without it
        print(f"Logo loading failed: {e}")

    # Company name - Bold and Centered
    p.set(align="center", width=2, height=2)
    p.text(f"{company_name}\n")

    # Address and Email - Centered
    p.set(align="center", width=1, height=1)
    p.text(f"{address}\n")
    p.text(f"{email}\n\n")

    # Date and Time on same line
    now = datetime.now()
    date_str = now.strftime("%m/%d/%Y").lstrip("0").replace("/0", "/")
    time_str = now.strftime("%I:%M %p").lstrip("0")

    p.text(f"{date_str}  {time_str}\n")
    p.text(f"Station: 1\n")
    p.text(f"Ticket: #{ticket_number}\n")
    p.text("------------------------------------------------\n")

    # Items - Left aligned for better readability on 80mm paper
    p.set(align="left")
    total = 0
    item_counts = {}
    items_str = ""

    for item_id, name, price in cart:
        if name in item_counts:
            item_counts[name]["qty"] += 1
        else:
            item_counts[name] = {"qty": 1, "price": price, "id": item_id}

    for name, data in item_counts.items():
        qty = data["qty"]
        price = data["price"]
        item_total = qty * price
        total += item_total

        items_str += f"{name} x{qty} @ ${price:.2f};"

        # Format: Qty x Item Name              $Price
        # 48 characters wide for 80mm thermal printer
        item_line = f"{qty} x {name}"

        # Truncate item name if too long (max 36 chars for name to leave room for price)
        if len(item_line) > 36:
            item_line = item_line[:33] + "..."

        # Price aligned to the right
        price_str = f"${item_total:.2f}"
        spaces_needed = 48 - len(item_line) - len(price_str)

        p.text(f"{item_line}{' ' * spaces_needed}{price_str}\n")

        # Update inventory
        cur.execute(
            "UPDATE inventory SET quantity = quantity - ? WHERE id = ?",
            (qty, data["id"]),
        )

    conn.commit()

    # Check and move out of stock items after updating inventory
    check_and_move_out_of_stock()

    # Separator
    p.text("------------------------------------------------\n")

    # Subtotal
    subtotal_str = f"${total:.2f}"
    spaces = 48 - len("SUBTOTAL") - len(subtotal_str)
    p.text(f"SUBTOTAL{' ' * spaces}{subtotal_str}\n")

    p.text("================================================\n")

    # Total - Large and centered
    p.set(align="center", width=2, height=2)
    p.text(f"TOTAL: ${total:.2f}\n")

    # Payment details - normal size, left aligned
    p.set(align="left", width=1, height=1)
    p.text("================================================\n")

    cash_str = f"${total:.2f}"
    spaces = 48 - len("CASH") - len(cash_str)
    p.text(f"CASH{' ' * spaces}{cash_str}\n")

    change_str = "$0.00"
    spaces = 48 - len("CHANGE") - len(change_str)
    p.text(f"CHANGE{' ' * spaces}{change_str}\n")

    p.text("------------------------------------------------\n")

    # Footer - Centered
    p.set(align="center")
    p.text("\nThank you for shopping with us!\n\n")
    p.text("Entracte Point Of Sale\n")
    p.text("Visit us:\n")
    p.text("https://entractesolutions.com\n\n\n")

    p.cut()

    # Save receipt record
    cur.execute(
        "INSERT INTO receipts (ticket_number, date_time, total, items) VALUES (?, ?, ?, ?)",
        (ticket_number, now.strftime("%Y-%m-%d %H:%M:%S"), total, items_str),
    )
    conn.commit()

    print_raw(p.output)

    cart.clear()
    for item in cart_tree.get_children():
        cart_tree.delete(item)
    update_total()
    load_pos_inventory()

    messagebox.showinfo("Success", f"Receipt #{ticket_number} printed successfully!")


def search_inventory(event=None):
    query = search_entry.get().strip().lower()

    for item in items_tree.get_children():
        items_tree.delete(item)

    if query:
        cur.execute(
            "SELECT id, name, price, quantity, category FROM inventory WHERE (LOWER(name) LIKE ? OR LOWER(category) LIKE ?) AND quantity > 0 ORDER BY category, name",
            (f"%{query}%", f"%{query}%"),
        )
    else:
        cur.execute(
            "SELECT id, name, price, quantity, category FROM inventory WHERE quantity > 0 ORDER BY category, name"
        )

    for id, n, p, q, cat in cur.fetchall():
        items_tree.insert(
            "", END, values=(id, n, f"${p:.2f}", q, cat or "General"), tags=("item",)
        )


def open_user_settings():
    """Open user settings window for printer configuration"""
    global settings_window

    if settings_window is not None and settings_window.winfo_exists():
        settings_window.lift()
        return

    settings_window = Toplevel(root)
    settings_window.title("Settings")
    settings_window.geometry("500x300")
    settings_window.configure(bg=BG_COLOR)
    settings_window.resizable(False, False)
    settings_window.transient(root)

    # Header
    header_frame = Frame(settings_window, bg=SIDEBAR_COLOR)
    header_frame.pack(fill=X)

    Label(
        header_frame,
        text="SETTINGS",
        font=("Segoe UI", 18, "bold"),
        bg=SIDEBAR_COLOR,
        fg=TEXT_LIGHT,
    ).pack(pady=20)

    # Content
    content_frame = Frame(settings_window, bg=BG_COLOR)
    content_frame.pack(fill=BOTH, expand=True, padx=40, pady=40)

    Label(
        content_frame,
        text="Printer Name",
        font=("Segoe UI", 11),
        bg=BG_COLOR,
        fg=TEXT_DARK,
    ).pack(anchor=W, pady=(0, 5))

    printer_entry = Entry(
        content_frame,
        font=("Segoe UI", 12),
        relief=FLAT,
        bg=CARD_BG,
        fg=TEXT_DARK,
        insertbackground=TEXT_DARK,
    )
    printer_entry.pack(fill=X, ipady=10, pady=(0, 30))

    # Load current printer name
    printer_name, _, _, _, _, _ = load_settings()
    printer_entry.insert(0, printer_name)

    def save_printer_settings():
        printer = printer_entry.get().strip()

        if not printer:
            messagebox.showerror(
                "Error", "Printer name is required", parent=settings_window
            )
            return

        # Get current settings and only update printer
        _, company, address, email, username, password = load_settings()

        cur.execute(
            """UPDATE settings SET printer_name = ?
               WHERE id = 1""",
            (printer,),
        )
        conn.commit()

        global PRINTER_NAME
        PRINTER_NAME, _, _, _, _, _ = load_settings()

        messagebox.showinfo(
            "Success", "Printer settings saved successfully!", parent=settings_window
        )
        settings_window.destroy()

    # Buttons
    btn_frame = Frame(content_frame, bg=BG_COLOR)
    btn_frame.pack()

    Button(
        btn_frame,
        text="Save",
        command=save_printer_settings,
        bg=SUCCESS_COLOR,
        fg=TEXT_LIGHT,
        font=("Segoe UI", 11, "bold"),
        width=12,
        relief=FLAT,
        cursor="hand2",
    ).pack(side=LEFT, padx=5)

    Button(
        btn_frame,
        text="Cancel",
        command=settings_window.destroy,
        bg="#95A5A6",
        fg=TEXT_LIGHT,
        font=("Segoe UI", 11, "bold"),
        width=12,
        relief=FLAT,
        cursor="hand2",
    ).pack(side=LEFT, padx=5)


def open_admin_panel():
    """Open admin login with styled login page"""
    global admin_window

    # Create login window
    login_window = Toplevel(root)
    login_window.title("Login")
    login_window.geometry("524x686")
    login_window.configure(bg="#F5F5F5")
    login_window.resizable(False, False)
    login_window.grab_set()
    login_window.transient(root)

    result = {"authenticated": False}

    # Header with dark blue background
    header_frame = Frame(login_window, bg="#2C3E50", height=230)
    header_frame.pack(fill=X)
    header_frame.pack_propagate(False)

    Label(
        header_frame,
        text="ENTRACTE",
        font=("Segoe UI", 36, "bold"),
        bg="#2C3E50",
        fg="white",
    ).pack(pady=(50, 0))

    Label(
        header_frame,
        text="POINT OF SALE SYSTEM",
        font=("Segoe UI", 14),
        bg="#2C3E50",
        fg="#3498DB",
    ).pack(pady=(10, 0))

    # Form area
    form_frame = Frame(login_window, bg="#F5F5F5")
    form_frame.pack(fill=BOTH, expand=True, padx=60, pady=40)

    # Username
    Label(
        form_frame, text="Username", font=("Segoe UI", 11), bg="#F5F5F5", fg="#5A6C7D"
    ).pack(anchor=W, pady=(0, 5))

    username_entry = Entry(
        form_frame,
        font=("Segoe UI", 12),
        relief=FLAT,
        bg="white",
        fg="#2C3E50",
        insertbackground="#2C3E50",
    )
    username_entry.pack(fill=X, ipady=12, pady=(0, 20))
    username_entry.focus()

    # Password
    Label(
        form_frame, text="Password", font=("Segoe UI", 11), bg="#F5F5F5", fg="#5A6C7D"
    ).pack(anchor=W, pady=(0, 5))

    password_entry = Entry(
        form_frame,
        font=("Segoe UI", 12),
        relief=FLAT,
        bg="white",
        fg="#2C3E50",
        insertbackground="#2C3E50",
        show="●",
    )
    password_entry.pack(fill=X, ipady=12, pady=(0, 30))

    def check_login():
        entered_username = username_entry.get().strip()
        entered_password = password_entry.get()
        _, _, _, _, admin_username, admin_password = load_settings()

        if entered_username == admin_username and entered_password == admin_password:
            result["authenticated"] = True
            login_window.destroy()
        else:
            messagebox.showerror(
                "Access Denied", "Incorrect username or password!", parent=login_window
            )
            password_entry.delete(0, END)

    # Login button
    login_btn = Button(
        form_frame,
        text="LOGIN",
        command=check_login,
        bg="#3498DB",
        fg="white",
        font=("Segoe UI", 12, "bold"),
        relief=FLAT,
        cursor="hand2",
        activebackground="#2980B9",
        activeforeground="white",
    )
    login_btn.pack(fill=X, ipady=12)

    # Bind Enter key
    username_entry.bind("<Return>", lambda e: password_entry.focus())
    password_entry.bind("<Return>", lambda e: check_login())

    login_window.wait_window()

    if not result["authenticated"]:
        return

    # Create admin window
    if admin_window is not None and admin_window.winfo_exists():
        admin_window.lift()
        return

    create_admin_window()


# Global functions for admin panel
def admin_load_inventory():
    """Load inventory in admin panel"""
    if admin_window is None or not admin_window.winfo_exists():
        return

    for item in admin_window.admin_items_tree.get_children():
        admin_window.admin_items_tree.delete(item)

    cur.execute(
        "SELECT id, name, price, quantity, category FROM inventory ORDER BY category, name"
    )
    for id, n, p, q, cat in cur.fetchall():
        admin_window.admin_items_tree.insert(
            "",
            END,
            values=(id, n, f"${p:.2f}", q, cat or "General"),
            tags=("item",),
        )


def admin_load_out_of_stock():
    """Load out of stock items"""
    if admin_window is None or not admin_window.winfo_exists():
        return

    for item in admin_window.out_of_stock_tree.get_children():
        admin_window.out_of_stock_tree.delete(item)

    cur.execute(
        "SELECT id, original_id, name, price, category, date_out FROM out_of_stock ORDER BY date_out DESC"
    )
    for id, orig_id, name, price, category, date_out in cur.fetchall():
        # Format date
        try:
            dt_obj = datetime.strptime(date_out, "%Y-%m-%d %H:%M:%S")
            formatted_date = dt_obj.strftime("%m/%d/%Y %I:%M %p")
        except:
            formatted_date = date_out

        admin_window.out_of_stock_tree.insert(
            "",
            END,
            values=(
                id,
                orig_id,
                name,
                f"${price:.2f}",
                category or "General",
                formatted_date,
            ),
        )


def upload_inventory_file():
    """Upload CSV or Excel file to update inventory"""
    file_path = filedialog.askopenfilename(
        parent=admin_window,
        title="Select Inventory File",
        filetypes=[
            ("Excel Files", "*.xlsx *.xls"),
            ("CSV Files", "*.csv"),
            ("All Files", "*.*"),
        ],
    )

    if not file_path:
        return

    try:
        # Read the file based on extension
        file_ext = os.path.splitext(file_path)[1].lower()

        if file_ext in [".xlsx", ".xls"]:
            df = pd.read_excel(file_path)
        elif file_ext == ".csv":
            df = pd.read_csv(file_path)
        else:
            messagebox.showerror(
                "Invalid File",
                "Please select a valid Excel (.xlsx, .xls) or CSV (.csv) file",
                parent=admin_window,
            )
            return

        # Validate required columns (case-insensitive)
        df.columns = df.columns.str.strip().str.lower()
        required_columns = ["name", "price", "quantity"]

        missing_columns = [col for col in required_columns if col not in df.columns]
        if missing_columns:
            messagebox.showerror(
                "Invalid File Format",
                f"Missing required columns: {', '.join(missing_columns)}\n\n"
                f"Required columns: name, price, quantity\n"
                f"Optional column: category",
                parent=admin_window,
            )
            return

        # Add category column if not present
        if "category" not in df.columns:
            df["category"] = "General"

        # Clean and validate data
        success_count = 0
        error_count = 0
        errors = []

        for index, row in df.iterrows():
            try:
                name = str(row["name"]).strip()
                price = float(row["price"])
                quantity = int(row["quantity"])
                category = str(row.get("category", "General")).strip()

                if not category:
                    category = "General"

                # Validate values
                if not name:
                    errors.append(f"Row {index + 2}: Empty name")
                    error_count += 1
                    continue

                if price < 0:
                    errors.append(f"Row {index + 2}: Negative price for '{name}'")
                    error_count += 1
                    continue

                if quantity < 0:
                    errors.append(f"Row {index + 2}: Negative quantity for '{name}'")
                    error_count += 1
                    continue

                # Check if item exists
                cur.execute(
                    "SELECT id, quantity FROM inventory WHERE LOWER(name) = LOWER(?)",
                    (name,),
                )
                existing = cur.fetchone()

                if existing:
                    # Update existing item - ADD the new quantity to existing quantity
                    new_quantity = existing[1] + quantity
                    cur.execute(
                        "UPDATE inventory SET price = ?, quantity = ?, category = ? WHERE id = ?",
                        (price, new_quantity, category, existing[0]),
                    )
                else:
                    # Insert new item
                    cur.execute(
                        "INSERT INTO inventory (name, price, quantity, category) VALUES (?, ?, ?, ?)",
                        (name, price, quantity, category),
                    )

                success_count += 1

            except Exception as e:
                errors.append(f"Row {index + 2}: {str(e)}")
                error_count += 1

        conn.commit()

        # Refresh displays
        admin_load_inventory()
        load_pos_inventory()

        # Show results
        result_msg = f"Successfully imported {success_count} items"
        if error_count > 0:
            result_msg += f"\n{error_count} errors occurred"
            if len(errors) <= 10:
                result_msg += "\n\nErrors:\n" + "\n".join(errors)
            else:
                result_msg += f"\n\nShowing first 10 errors:\n" + "\n".join(errors[:10])
                result_msg += f"\n... and {len(errors) - 10} more"

        if error_count > 0:
            messagebox.showwarning(
                "Import Complete with Errors", result_msg, parent=admin_window
            )
        else:
            messagebox.showinfo("Import Successful", result_msg, parent=admin_window)

    except Exception as e:
        messagebox.showerror(
            "Import Error", f"Failed to import file:\n{str(e)}", parent=admin_window
        )


def export_inventory_file():
    """Export inventory to Excel file"""
    try:
        # Ask user where to save the file
        file_path = filedialog.asksaveasfilename(
            parent=admin_window,
            title="Export Inventory",
            defaultextension=".xlsx",
            filetypes=[
                ("Excel Files", "*.xlsx"),
                ("CSV Files", "*.csv"),
                ("All Files", "*.*"),
            ],
            initialfile="inventory_export.xlsx",
        )

        if not file_path:
            return

        # Get all inventory data
        cur.execute(
            "SELECT id, name, price, quantity, category FROM inventory ORDER BY category, name"
        )
        data = cur.fetchall()

        if not data:
            messagebox.showinfo(
                "No Data", "No inventory data to export", parent=admin_window
            )
            return

        # Create DataFrame
        df = pd.DataFrame(data, columns=["ID", "Name", "Price", "Quantity", "Category"])

        # Determine file type and save
        file_ext = os.path.splitext(file_path)[1].lower()

        if file_ext == ".csv":
            df.to_csv(file_path, index=False)
        else:
            # Save as Excel with formatting
            with pd.ExcelWriter(file_path, engine="openpyxl") as writer:
                df.to_excel(writer, index=False, sheet_name="Inventory")

                # Get the workbook and worksheet
                worksheet = writer.sheets["Inventory"]

                # Auto-adjust column widths
                for idx, col in enumerate(df.columns):
                    max_length = max(df[col].astype(str).apply(len).max(), len(col)) + 2
                    worksheet.column_dimensions[chr(65 + idx)].width = max_length

        messagebox.showinfo(
            "Export Successful",
            f"Inventory exported successfully!\n\n{len(data)} items exported to:\n{file_path}",
            parent=admin_window,
        )

    except Exception as e:
        messagebox.showerror(
            "Export Error",
            f"Failed to export inventory:\n{str(e)}",
            parent=admin_window,
        )


def export_out_of_stock_file():
    """Export out of stock items to Excel file"""
    try:
        # Ask user where to save the file
        file_path = filedialog.asksaveasfilename(
            parent=admin_window,
            title="Export Out of Stock Items",
            defaultextension=".xlsx",
            filetypes=[
                ("Excel Files", "*.xlsx"),
                ("CSV Files", "*.csv"),
                ("All Files", "*.*"),
            ],
            initialfile="out_of_stock_export.xlsx",
        )

        if not file_path:
            return

        # Get all out of stock data
        cur.execute(
            "SELECT id, original_id, name, price, category, date_out FROM out_of_stock ORDER BY date_out DESC"
        )
        data = cur.fetchall()

        if not data:
            messagebox.showinfo(
                "No Data", "No out of stock items to export", parent=admin_window
            )
            return

        # Create DataFrame
        df = pd.DataFrame(
            data, columns=["ID", "Original ID", "Name", "Price", "Category", "Date Out"]
        )

        # Determine file type and save
        file_ext = os.path.splitext(file_path)[1].lower()

        if file_ext == ".csv":
            df.to_csv(file_path, index=False)
        else:
            # Save as Excel with formatting
            with pd.ExcelWriter(file_path, engine="openpyxl") as writer:
                df.to_excel(writer, index=False, sheet_name="Out of Stock")

                # Get the workbook and worksheet
                worksheet = writer.sheets["Out of Stock"]

                # Auto-adjust column widths
                for idx, col in enumerate(df.columns):
                    max_length = max(df[col].astype(str).apply(len).max(), len(col)) + 2
                    worksheet.column_dimensions[chr(65 + idx)].width = max_length

        messagebox.showinfo(
            "Export Successful",
            f"Out of stock items exported successfully!\n\n{len(data)} items exported to:\n{file_path}",
            parent=admin_window,
        )

    except Exception as e:
        messagebox.showerror(
            "Export Error",
            f"Failed to export out of stock items:\n{str(e)}",
            parent=admin_window,
        )


def admin_edit_item():
    """Edit selected inventory item - NEW FUNCTION"""
    selected = admin_window.admin_items_tree.selection()
    if not selected:
        messagebox.showwarning(
            "Selection", "Please select an item to edit", parent=admin_window
        )
        return

    if len(selected) > 1:
        messagebox.showwarning(
            "Selection", "Please select only one item to edit", parent=admin_window
        )
        return

    # Get selected item data
    item = admin_window.admin_items_tree.item(selected[0])
    values = item["values"]
    item_id = values[0]
    current_name = values[1]
    current_price = float(values[2].replace("$", ""))
    current_qty = int(values[3])
    current_category = values[4]

    # Populate form fields with current values
    admin_window.admin_name_entry.delete(0, END)
    admin_window.admin_name_entry.insert(0, current_name)

    admin_window.admin_price_entry.delete(0, END)
    admin_window.admin_price_entry.insert(0, str(current_price))

    admin_window.admin_qty_entry.delete(0, END)
    admin_window.admin_qty_entry.insert(0, str(current_qty))

    admin_window.admin_category_entry.delete(0, END)
    admin_window.admin_category_entry.insert(0, current_category)

    # Store the item_id for updating
    admin_window.editing_item_id = item_id

    # Change form title
    admin_window.form_title_label.config(text="EDIT ITEM")

    # Update button text and colors
    admin_window.add_button.itemconfig(admin_window.add_button.text, text="Update Item")
    admin_window.add_button.itemconfig(admin_window.add_button.rect, fill="#F39C12")
    admin_window.add_button.bg_color = "#F39C12"

    # Change upload button to cancel
    admin_window.upload_button.itemconfig(
        admin_window.upload_button.text, text="Cancel Edit"
    )
    admin_window.upload_button.itemconfig(
        admin_window.upload_button.rect, fill="#95A5A6"
    )
    admin_window.upload_button.bg_color = "#95A5A6"


def create_admin_window():
    """Create the admin management window"""
    global admin_window

    admin_window = Toplevel(root)
    admin_window.title("Admin Panel - Management")
    admin_window.geometry("1400x800")
    admin_window.configure(bg=BG_COLOR)
    admin_window.resizable(False, False)

    # Create notebook for tabs
    notebook = ttk.Notebook(admin_window)
    notebook.pack(fill=BOTH, expand=True, padx=10, pady=10)

    # Style for notebook
    style = ttk.Style()
    style.configure("TNotebook.Tab", font=("Segoe UI", 11, "bold"), padding=[20, 10])

    # ===== MANAGE INVENTORY TAB =====
    inventory_tab = Frame(notebook, bg=BG_COLOR)
    notebook.add(inventory_tab, text="📦 Manage Inventory")

    # Top section with search
    inv_top_bar = Frame(inventory_tab, bg=BG_COLOR)
    inv_top_bar.pack(fill=X, pady=20, padx=20)

    Label(
        inv_top_bar,
        text="Inventory Management",
        font=("Segoe UI", 20, "bold"),
        bg=BG_COLOR,
        fg=TEXT_DARK,
    ).pack(side=LEFT)

    # Search
    search_admin_frame = Frame(
        inv_top_bar,
        bg=CARD_BG,
        relief=SOLID,
        bd=1,
        highlightthickness=1,
        highlightbackground="#BDC3C7",
    )
    search_admin_frame.pack(side=RIGHT)

    admin_window.search_admin_entry = Entry(
        search_admin_frame,
        font=("Segoe UI", 11),
        relief=FLAT,
        bg=CARD_BG,
        fg=TEXT_DARK,
        width=25,
        bd=0,
    )
    admin_window.search_admin_entry.pack(side=LEFT, padx=10, pady=8)

    Label(search_admin_frame, text="🔍", font=("Segoe UI", 14), bg=CARD_BG).pack(
        side=LEFT, padx=(0, 10)
    )

    # Main content
    inv_content = Frame(inventory_tab, bg=BG_COLOR)
    inv_content.pack(fill=BOTH, expand=True, padx=20)

    # Inventory table
    inv_table_frame = Frame(inv_content, bg=CARD_BG)
    inv_table_frame.pack(side=LEFT, fill=BOTH, expand=True, padx=(0, 10))

    inv_scroll = Scrollbar(inv_table_frame)
    inv_scroll.pack(side=RIGHT, fill=Y)

    admin_window.admin_items_tree = ttk.Treeview(
        inv_table_frame,
        columns=("ID", "Name", "Price", "Stock", "Category"),
        show="headings",
        yscrollcommand=inv_scroll.set,
        height=22,
        selectmode="extended",
    )
    admin_window.admin_items_tree.pack(fill=BOTH, expand=True, pady=10)
    inv_scroll.config(command=admin_window.admin_items_tree.yview)

    admin_window.admin_items_tree.heading("ID", text="ID")
    admin_window.admin_items_tree.heading("Name", text="Product Name")
    admin_window.admin_items_tree.heading("Price", text="Price")
    admin_window.admin_items_tree.heading("Stock", text="Stock")
    admin_window.admin_items_tree.heading("Category", text="Category")

    admin_window.admin_items_tree.column("ID", width=50, anchor=CENTER)
    admin_window.admin_items_tree.column("Name", width=200, anchor=W)
    admin_window.admin_items_tree.column("Price", width=100, anchor=CENTER)
    admin_window.admin_items_tree.column("Stock", width=100, anchor=CENTER)
    admin_window.admin_items_tree.column("Category", width=150, anchor=W)

    # EDIT and DELETE BUTTONS - BOTTOM RIGHT OF INVENTORY TABLE
    def admin_delete_items():
        selected = admin_window.admin_items_tree.selection()
        if not selected:
            messagebox.showwarning(
                "Selection", "Please select item(s) to delete", parent=admin_window
            )
            return

        items_to_delete = []
        for sel in selected:
            item = admin_window.admin_items_tree.item(sel)
            values = item["values"]
            item_id = values[0]
            name = values[1]
            items_to_delete.append((item_id, name))

        if len(items_to_delete) == 1:
            message = f"Are you sure you want to delete '{items_to_delete[0][1]}'?"
        else:
            message = f"Are you sure you want to delete {len(items_to_delete)} items?"

        if messagebox.askyesno("Delete Items", message, parent=admin_window):
            for item_id, name in items_to_delete:
                cur.execute("DELETE FROM inventory WHERE id = ?", (item_id,))

            conn.commit()
            admin_load_inventory()
            load_pos_inventory()  # Refresh main window

            if len(items_to_delete) == 1:
                messagebox.showinfo(
                    "Success", "Item deleted successfully!", parent=admin_window
                )
            else:
                messagebox.showinfo(
                    "Success",
                    f"{len(items_to_delete)} items deleted successfully!",
                    parent=admin_window,
                )

    # Button container at bottom right
    action_btn_frame = Frame(inv_table_frame, bg=CARD_BG)
    action_btn_frame.pack(side=BOTTOM, fill=X, pady=10, padx=20)

    # Helper text on the left
    Label(
        action_btn_frame,
        text="Select items above (Ctrl/Shift for multiple, single for edit)",
        font=("Segoe UI", 9),
        bg=CARD_BG,
        fg="#7F8C8D",
    ).pack(side=LEFT)

    # Export button (new position - rightmost)
    Button(
        action_btn_frame,
        text="📥 Export",
        command=export_inventory_file,
        bg="#16A085",  # Teal color
        fg=TEXT_LIGHT,
        font=("Segoe UI", 10, "bold"),
        relief=FLAT,
        cursor="hand2",
        width=12,
        height=1,
        activebackground="#138D75",
        activeforeground="white",
    ).pack(side=RIGHT, padx=(10, 0))

    # Edit button
    Button(
        action_btn_frame,
        text="✏️ Edit Selected",
        command=admin_edit_item,
        bg="#F39C12",  # Orange color
        fg=TEXT_LIGHT,
        font=("Segoe UI", 10, "bold"),
        relief=FLAT,
        cursor="hand2",
        width=15,
        height=1,
        activebackground="#E67E22",
        activeforeground="white",
    ).pack(side=RIGHT, padx=(10, 0))

    # Delete button
    Button(
        action_btn_frame,
        text="🗑️ Delete Selected",
        command=admin_delete_items,
        bg=DANGER_COLOR,
        fg=TEXT_LIGHT,
        font=("Segoe UI", 10, "bold"),
        relief=FLAT,
        cursor="hand2",
        width=18,
        height=1,
        activebackground="#C0392B",
        activeforeground="white",
    ).pack(side=RIGHT)

    # Add form
    add_form = Frame(inv_content, bg=CARD_BG, width=350)
    add_form.pack(side=LEFT, fill=Y, padx=(10, 0))
    add_form.pack_propagate(False)

    # Store reference to add_form for later use
    admin_window.add_form = add_form

    # Initialize editing mode flag
    admin_window.editing_item_id = None

    admin_window.form_title_label = Label(
        add_form,
        text="ADD NEW ITEM",
        font=("Segoe UI", 16, "bold"),
        bg=CARD_BG,
        fg=TEXT_DARK,
    )
    admin_window.form_title_label.pack(pady=30)

    Label(
        add_form, text="Item Name", font=("Segoe UI", 11), bg=CARD_BG, fg=TEXT_DARK
    ).pack(anchor=W, padx=30, pady=(10, 5))
    admin_window.admin_name_entry = Entry(
        add_form,
        font=("Segoe UI", 12),
        relief=FLAT,
        bg="#F5F5F5",
        fg=TEXT_DARK,
        insertbackground=TEXT_DARK,
    )
    admin_window.admin_name_entry.pack(fill=X, padx=30, ipady=10, pady=(0, 15))

    Label(
        add_form, text="Price ($)", font=("Segoe UI", 11), bg=CARD_BG, fg=TEXT_DARK
    ).pack(anchor=W, padx=30, pady=(10, 5))
    admin_window.admin_price_entry = Entry(
        add_form,
        font=("Segoe UI", 12),
        relief=FLAT,
        bg="#F5F5F5",
        fg=TEXT_DARK,
        insertbackground=TEXT_DARK,
    )
    admin_window.admin_price_entry.pack(fill=X, padx=30, ipady=10, pady=(0, 15))

    Label(
        add_form, text="Quantity", font=("Segoe UI", 11), bg=CARD_BG, fg=TEXT_DARK
    ).pack(anchor=W, padx=30, pady=(10, 5))
    admin_window.admin_qty_entry = Entry(
        add_form,
        font=("Segoe UI", 12),
        relief=FLAT,
        bg="#F5F5F5",
        fg=TEXT_DARK,
        insertbackground=TEXT_DARK,
    )
    admin_window.admin_qty_entry.pack(fill=X, padx=30, ipady=10, pady=(0, 15))

    Label(
        add_form, text="Category", font=("Segoe UI", 11), bg=CARD_BG, fg=TEXT_DARK
    ).pack(anchor=W, padx=30, pady=(10, 5))
    admin_window.admin_category_entry = Entry(
        add_form,
        font=("Segoe UI", 12),
        relief=FLAT,
        bg="#F5F5F5",
        fg=TEXT_DARK,
        insertbackground=TEXT_DARK,
    )
    admin_window.admin_category_entry.pack(fill=X, padx=30, ipady=10, pady=(0, 30))

    def admin_add_item():
        name = admin_window.admin_name_entry.get().strip()
        price_text = admin_window.admin_price_entry.get().strip()
        qty_text = admin_window.admin_qty_entry.get().strip()
        category = admin_window.admin_category_entry.get().strip()

        if not name or not price_text or not qty_text:
            messagebox.showerror(
                "Error", "Please fill in name, price, and quantity", parent=admin_window
            )
            return

        # Set default category if empty
        if not category:
            category = "General"

        try:
            price = float(price_text)
            qty = int(qty_text)

            if price <= 0 or qty < 0:
                raise ValueError(
                    "Price must be positive and quantity cannot be negative"
                )

            # Check if in edit mode
            if (
                hasattr(admin_window, "editing_item_id")
                and admin_window.editing_item_id
            ):
                # UPDATE existing item
                cur.execute(
                    "UPDATE inventory SET name = ?, price = ?, quantity = ?, category = ? WHERE id = ?",
                    (name, price, qty, category, admin_window.editing_item_id),
                )
                success_msg = "Item updated successfully!"
                # Exit edit mode
                admin_window.editing_item_id = None
                restore_add_mode()
            else:
                # INSERT new item
                cur.execute(
                    "INSERT INTO inventory (name, price, quantity, category) VALUES (?, ?, ?, ?)",
                    (name, price, qty, category),
                )
                success_msg = "Item added successfully!"

            conn.commit()
            admin_load_inventory()
            load_pos_inventory()  # Refresh main window

            # Check and move out of stock items
            check_and_move_out_of_stock()

            # Clear form
            admin_window.admin_name_entry.delete(0, END)
            admin_window.admin_price_entry.delete(0, END)
            admin_window.admin_qty_entry.delete(0, END)
            admin_window.admin_category_entry.delete(0, END)

            messagebox.showinfo("Success", success_msg, parent=admin_window)
        except ValueError as e:
            messagebox.showerror(
                "Error", f"Invalid input: {str(e)}", parent=admin_window
            )

    def cancel_edit_mode():
        # Clear form
        admin_window.admin_name_entry.delete(0, END)
        admin_window.admin_price_entry.delete(0, END)
        admin_window.admin_qty_entry.delete(0, END)
        admin_window.admin_category_entry.delete(0, END)

        # Exit edit mode
        admin_window.editing_item_id = None
        restore_add_mode()

    def restore_add_mode():
        """Restore the form to Add mode"""
        # Change form title back
        admin_window.form_title_label.config(text="ADD NEW ITEM")

        # Restore Add button
        admin_window.add_button.itemconfig(
            admin_window.add_button.text, text="Add Item"
        )
        admin_window.add_button.itemconfig(
            admin_window.add_button.rect, fill=SUCCESS_COLOR
        )
        admin_window.add_button.bg_color = SUCCESS_COLOR

        # Restore Upload button
        admin_window.upload_button.itemconfig(
            admin_window.upload_button.text, text="📤 Upload File"
        )
        admin_window.upload_button.itemconfig(
            admin_window.upload_button.rect, fill=ACCENT_COLOR
        )
        admin_window.upload_button.bg_color = ACCENT_COLOR

    # Store button references for later manipulation
    admin_window.add_button = ModernButton(
        add_form,
        "Add Item",
        admin_add_item,
        SUCCESS_COLOR,
        TEXT_LIGHT,
        width=290,
        height=50,
    )
    admin_window.add_button.pack(pady=10)

    # UPLOAD BUTTON - Added below Add Item button
    # Create a wrapper function to handle both upload and cancel edit
    def upload_or_cancel():
        if hasattr(admin_window, "editing_item_id") and admin_window.editing_item_id:
            cancel_edit_mode()
        else:
            upload_inventory_file()

    admin_window.upload_button = ModernButton(
        add_form,
        "📤 Upload File",
        upload_or_cancel,
        ACCENT_COLOR,
        TEXT_LIGHT,
        width=290,
        height=50,
    )
    admin_window.upload_button.pack(pady=10)

    # ===== SALES HISTORY TAB =====
    history_tab = Frame(notebook, bg=BG_COLOR)
    notebook.add(history_tab, text="📜 Sales History")

    hist_top_bar = Frame(history_tab, bg=BG_COLOR)
    hist_top_bar.pack(fill=X, pady=20, padx=20)

    Label(
        hist_top_bar,
        text="Sales History",
        font=("Segoe UI", 20, "bold"),
        bg=BG_COLOR,
        fg=TEXT_DARK,
    ).pack(side=LEFT)

    # History search
    search_hist_frame = Frame(
        hist_top_bar,
        bg=CARD_BG,
        relief=SOLID,
        bd=1,
        highlightthickness=1,
        highlightbackground="#BDC3C7",
    )
    search_hist_frame.pack(side=RIGHT)

    admin_window.search_hist_entry = Entry(
        search_hist_frame,
        font=("Segoe UI", 11),
        relief=FLAT,
        bg=CARD_BG,
        fg=TEXT_DARK,
        width=25,
        bd=0,
    )
    admin_window.search_hist_entry.pack(side=LEFT, padx=10, pady=8)

    Label(search_hist_frame, text="🔍", font=("Segoe UI", 14), bg=CARD_BG).pack(
        side=LEFT, padx=(0, 10)
    )

    # History table
    hist_table_frame = Frame(history_tab, bg=CARD_BG)
    hist_table_frame.pack(fill=BOTH, expand=True, padx=20, pady=(0, 20))

    hist_scroll = Scrollbar(hist_table_frame)
    hist_scroll.pack(side=RIGHT, fill=Y)

    admin_window.history_tree = ttk.Treeview(
        hist_table_frame,
        columns=("Ticket", "DateTime", "Total", "Items"),
        show="headings",
        yscrollcommand=hist_scroll.set,
        height=30,
    )
    admin_window.history_tree.pack(fill=BOTH, expand=True)
    hist_scroll.config(command=admin_window.history_tree.yview)

    admin_window.history_tree.heading("Ticket", text="Ticket #")
    admin_window.history_tree.heading("DateTime", text="Date & Time")
    admin_window.history_tree.heading("Total", text="Total")
    admin_window.history_tree.heading("Items", text="Items")

    admin_window.history_tree.column("Ticket", width=100, anchor=CENTER)
    admin_window.history_tree.column("DateTime", width=200, anchor=CENTER)
    admin_window.history_tree.column("Total", width=100, anchor=CENTER)
    admin_window.history_tree.column("Items", width=600, anchor=W)

    # ===== SETTINGS TAB =====
    settings_tab = Frame(notebook, bg=BG_COLOR)
    notebook.add(settings_tab, text="⚙️ Settings")

    # ===== OUT OF STOCK TAB =====
    out_of_stock_tab = Frame(notebook, bg=BG_COLOR)
    notebook.add(out_of_stock_tab, text="📭 Out of Stock")

    # ===== CASHIERS TAB =====
    cashiers_tab = Frame(notebook, bg=BG_COLOR)
    notebook.add(cashiers_tab, text="👤 Cashiers")

    # Cashiers header
    cashiers_top_bar = Frame(cashiers_tab, bg=BG_COLOR)
    cashiers_top_bar.pack(fill=X, pady=20, padx=20)

    Label(
        cashiers_top_bar,
        text="Cashier Management",
        font=("Segoe UI", 20, "bold"),
        bg=BG_COLOR,
        fg=TEXT_DARK,
    ).pack(side=LEFT)

    # Main content for cashiers
    cashiers_content = Frame(cashiers_tab, bg=BG_COLOR)
    cashiers_content.pack(fill=BOTH, expand=True, padx=20)

    # Cashiers table
    cashiers_table_frame = Frame(cashiers_content, bg=CARD_BG)
    cashiers_table_frame.pack(side=LEFT, fill=BOTH, expand=True, padx=(0, 10))

    cashiers_scroll = Scrollbar(cashiers_table_frame)
    cashiers_scroll.pack(side=RIGHT, fill=Y)

    admin_window.cashiers_tree = ttk.Treeview(
        cashiers_table_frame,
        columns=("ID", "Name", "Username", "Password", "Date Created"),
        show="headings",
        yscrollcommand=cashiers_scroll.set,
        height=22,
        selectmode="extended",
    )
    admin_window.cashiers_tree.pack(fill=BOTH, expand=True, pady=10)
    cashiers_scroll.config(command=admin_window.cashiers_tree.yview)

    admin_window.cashiers_tree.heading("ID", text="ID")
    admin_window.cashiers_tree.heading("Name", text="Full Name")
    admin_window.cashiers_tree.heading("Username", text="Username")
    admin_window.cashiers_tree.heading("Password", text="Password")
    admin_window.cashiers_tree.heading("Date Created", text="Date Created")

    admin_window.cashiers_tree.column("ID", width=50, anchor=CENTER)
    admin_window.cashiers_tree.column("Name", width=200, anchor=W)
    admin_window.cashiers_tree.column("Username", width=150, anchor=W)
    admin_window.cashiers_tree.column("Password", width=150, anchor=W)
    admin_window.cashiers_tree.column("Date Created", width=150, anchor=CENTER)

    # Action buttons for cashiers
    cashiers_btn_frame = Frame(cashiers_table_frame, bg=CARD_BG)
    cashiers_btn_frame.pack(side=BOTTOM, fill=X, pady=10, padx=20)

    Label(
        cashiers_btn_frame,
        text="Select cashiers (Ctrl/Shift for multiple, single for edit)",
        font=("Segoe UI", 9),
        bg=CARD_BG,
        fg="#7F8C8D",
    ).pack(side=LEFT)

    def delete_cashiers():
        selected = admin_window.cashiers_tree.selection()
        if not selected:
            messagebox.showwarning(
                "Selection", "Please select cashier(s) to delete", parent=admin_window
            )
            return

        cashiers_to_delete = []
        for sel in selected:
            item = admin_window.cashiers_tree.item(sel)
            values = item["values"]
            cashier_id = values[0]
            name = values[1]
            cashiers_to_delete.append((cashier_id, name))

        if len(cashiers_to_delete) == 1:
            message = (
                f"Are you sure you want to delete cashier '{cashiers_to_delete[0][1]}'?"
            )
        else:
            message = (
                f"Are you sure you want to delete {len(cashiers_to_delete)} cashiers?"
            )

        if messagebox.askyesno("Delete Cashiers", message, parent=admin_window):
            for cashier_id, name in cashiers_to_delete:
                cur.execute("DELETE FROM cashiers WHERE id = ?", (cashier_id,))

            conn.commit()
            admin_load_cashiers()

            if len(cashiers_to_delete) == 1:
                messagebox.showinfo(
                    "Success", "Cashier deleted successfully!", parent=admin_window
                )
            else:
                messagebox.showinfo(
                    "Success",
                    f"{len(cashiers_to_delete)} cashiers deleted successfully!",
                    parent=admin_window,
                )

    def edit_cashier():
        selected = admin_window.cashiers_tree.selection()
        if not selected:
            messagebox.showwarning(
                "Selection", "Please select a cashier to edit", parent=admin_window
            )
            return

        if len(selected) > 1:
            messagebox.showwarning(
                "Selection",
                "Please select only one cashier to edit",
                parent=admin_window,
            )
            return

        # Get selected cashier data
        item = admin_window.cashiers_tree.item(selected[0])
        values = item["values"]
        cashier_id = values[0]
        current_name = values[1]
        current_username = values[2]
        current_password = values[3]

        # Populate form fields
        admin_window.cashier_name_entry.delete(0, END)
        admin_window.cashier_name_entry.insert(0, current_name)

        admin_window.cashier_username_entry.delete(0, END)
        admin_window.cashier_username_entry.insert(0, current_username)

        admin_window.cashier_password_entry.delete(0, END)
        admin_window.cashier_password_entry.insert(0, current_password)

        # Store the cashier_id for updating
        admin_window.editing_cashier_id = cashier_id

        # Change form title
        admin_window.cashier_form_title.config(text="EDIT CASHIER")

        # Update button
        admin_window.add_cashier_button.itemconfig(
            admin_window.add_cashier_button.text, text="Update Cashier"
        )
        admin_window.add_cashier_button.itemconfig(
            admin_window.add_cashier_button.rect, fill="#F39C12"
        )
        admin_window.add_cashier_button.bg_color = "#F39C12"

    Button(
        cashiers_btn_frame,
        text="✏️ Edit Selected",
        command=edit_cashier,
        bg="#F39C12",
        fg=TEXT_LIGHT,
        font=("Segoe UI", 10, "bold"),
        relief=FLAT,
        cursor="hand2",
        width=15,
        height=1,
        activebackground="#E67E22",
        activeforeground="white",
    ).pack(side=RIGHT, padx=(10, 0))

    Button(
        cashiers_btn_frame,
        text="🗑️ Delete Selected",
        command=delete_cashiers,
        bg=DANGER_COLOR,
        fg=TEXT_LIGHT,
        font=("Segoe UI", 10, "bold"),
        relief=FLAT,
        cursor="hand2",
        width=18,
        height=1,
        activebackground="#C0392B",
        activeforeground="white",
    ).pack(side=RIGHT)

    # Cashier form
    cashier_form = Frame(cashiers_content, bg=CARD_BG, width=350)
    cashier_form.pack(side=LEFT, fill=Y, padx=(10, 0))
    cashier_form.pack_propagate(False)

    admin_window.editing_cashier_id = None

    admin_window.cashier_form_title = Label(
        cashier_form,
        text="ADD NEW CASHIER",
        font=("Segoe UI", 16, "bold"),
        bg=CARD_BG,
        fg=TEXT_DARK,
    )
    admin_window.cashier_form_title.pack(pady=30)

    Label(
        cashier_form, text="Full Name", font=("Segoe UI", 11), bg=CARD_BG, fg=TEXT_DARK
    ).pack(anchor=W, padx=30, pady=(10, 5))
    admin_window.cashier_name_entry = Entry(
        cashier_form,
        font=("Segoe UI", 12),
        relief=FLAT,
        bg="#F5F5F5",
        fg=TEXT_DARK,
        insertbackground=TEXT_DARK,
    )
    admin_window.cashier_name_entry.pack(fill=X, padx=30, ipady=10, pady=(0, 15))

    Label(
        cashier_form, text="Username", font=("Segoe UI", 11), bg=CARD_BG, fg=TEXT_DARK
    ).pack(anchor=W, padx=30, pady=(10, 5))
    admin_window.cashier_username_entry = Entry(
        cashier_form,
        font=("Segoe UI", 12),
        relief=FLAT,
        bg="#F5F5F5",
        fg=TEXT_DARK,
        insertbackground=TEXT_DARK,
    )
    admin_window.cashier_username_entry.pack(fill=X, padx=30, ipady=10, pady=(0, 15))

    Label(
        cashier_form, text="Password", font=("Segoe UI", 11), bg=CARD_BG, fg=TEXT_DARK
    ).pack(anchor=W, padx=30, pady=(10, 5))
    admin_window.cashier_password_entry = Entry(
        cashier_form,
        font=("Segoe UI", 12),
        relief=FLAT,
        bg="#F5F5F5",
        fg=TEXT_DARK,
        insertbackground=TEXT_DARK,
    )
    admin_window.cashier_password_entry.pack(fill=X, padx=30, ipady=10, pady=(0, 30))

    def add_cashier():
        name = admin_window.cashier_name_entry.get().strip()
        username = admin_window.cashier_username_entry.get().strip()
        password = admin_window.cashier_password_entry.get().strip()

        if not name or not username or not password:
            messagebox.showerror(
                "Error", "Please fill in all fields", parent=admin_window
            )
            return

        try:
            # Check if in edit mode
            if (
                hasattr(admin_window, "editing_cashier_id")
                and admin_window.editing_cashier_id
            ):
                # Check if username already exists (excluding current cashier)
                cur.execute(
                    "SELECT id FROM cashiers WHERE username = ? AND id != ?",
                    (username, admin_window.editing_cashier_id),
                )
                if cur.fetchone():
                    messagebox.showerror(
                        "Error", "Username already exists!", parent=admin_window
                    )
                    return

                # UPDATE existing cashier
                cur.execute(
                    "UPDATE cashiers SET name = ?, username = ?, password = ? WHERE id = ?",
                    (name, username, password, admin_window.editing_cashier_id),
                )
                success_msg = "Cashier updated successfully!"
                admin_window.editing_cashier_id = None
                restore_cashier_add_mode()
            else:
                # Check if username already exists
                cur.execute("SELECT id FROM cashiers WHERE username = ?", (username,))
                if cur.fetchone():
                    messagebox.showerror(
                        "Error", "Username already exists!", parent=admin_window
                    )
                    return

                # INSERT new cashier
                date_created = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                cur.execute(
                    "INSERT INTO cashiers (name, username, password, date_created) VALUES (?, ?, ?, ?)",
                    (name, username, password, date_created),
                )
                success_msg = "Cashier added successfully!"

            conn.commit()
            admin_load_cashiers()

            # Clear form
            admin_window.cashier_name_entry.delete(0, END)
            admin_window.cashier_username_entry.delete(0, END)
            admin_window.cashier_password_entry.delete(0, END)

            messagebox.showinfo("Success", success_msg, parent=admin_window)
        except Exception as e:
            messagebox.showerror(
                "Error", f"Failed to save cashier: {str(e)}", parent=admin_window
            )

    def restore_cashier_add_mode():
        """Restore the cashier form to Add mode"""
        admin_window.cashier_form_title.config(text="ADD NEW CASHIER")
        admin_window.add_cashier_button.itemconfig(
            admin_window.add_cashier_button.text, text="Add Cashier"
        )
        admin_window.add_cashier_button.itemconfig(
            admin_window.add_cashier_button.rect, fill=SUCCESS_COLOR
        )
        admin_window.add_cashier_button.bg_color = SUCCESS_COLOR

    admin_window.add_cashier_button = ModernButton(
        cashier_form,
        "Add Cashier",
        add_cashier,
        SUCCESS_COLOR,
        TEXT_LIGHT,
        width=290,
        height=50,
    )
    admin_window.add_cashier_button.pack(pady=10)

    def admin_load_cashiers():
        """Load cashiers"""
        for item in admin_window.cashiers_tree.get_children():
            admin_window.cashiers_tree.delete(item)

        cur.execute(
            "SELECT id, name, username, password, date_created FROM cashiers ORDER BY name"
        )
        for id, name, username, password, date_created in cur.fetchall():
            # Format date
            try:
                dt_obj = datetime.strptime(date_created, "%Y-%m-%d %H:%M:%S")
                formatted_date = dt_obj.strftime("%m/%d/%Y")
            except:
                formatted_date = date_created

            admin_window.cashiers_tree.insert(
                "",
                END,
                values=(id, name, username, password, formatted_date),
            )

    # Out of Stock header
    oos_top_bar = Frame(out_of_stock_tab, bg=BG_COLOR)
    oos_top_bar.pack(fill=X, pady=20, padx=20)

    Label(
        oos_top_bar,
        text="Out of Stock Items",
        font=("Segoe UI", 20, "bold"),
        bg=BG_COLOR,
        fg=TEXT_DARK,
    ).pack(side=LEFT)

    # Export button for out of stock
    Button(
        oos_top_bar,
        text="📥 Export Out of Stock",
        command=export_out_of_stock_file,
        bg="#16A085",
        fg=TEXT_LIGHT,
        font=("Segoe UI", 11, "bold"),
        relief=FLAT,
        cursor="hand2",
        width=20,
        height=1,
        activebackground="#138D75",
        activeforeground="white",
    ).pack(side=RIGHT)

    # Out of stock table
    oos_table_frame = Frame(out_of_stock_tab, bg=CARD_BG)
    oos_table_frame.pack(fill=BOTH, expand=True, padx=20, pady=(0, 20))

    oos_scroll = Scrollbar(oos_table_frame)
    oos_scroll.pack(side=RIGHT, fill=Y)

    admin_window.out_of_stock_tree = ttk.Treeview(
        oos_table_frame,
        columns=("ID", "Original ID", "Name", "Price", "Category", "Date Out"),
        show="headings",
        yscrollcommand=oos_scroll.set,
        height=28,
        selectmode="extended",
    )
    admin_window.out_of_stock_tree.pack(fill=BOTH, expand=True, pady=10, padx=10)
    oos_scroll.config(command=admin_window.out_of_stock_tree.yview)

    admin_window.out_of_stock_tree.heading("ID", text="ID")
    admin_window.out_of_stock_tree.heading("Original ID", text="Original ID")
    admin_window.out_of_stock_tree.heading("Name", text="Product Name")
    admin_window.out_of_stock_tree.heading("Price", text="Price")
    admin_window.out_of_stock_tree.heading("Category", text="Category")
    admin_window.out_of_stock_tree.heading("Date Out", text="Date Out of Stock")

    admin_window.out_of_stock_tree.column("ID", width=50, anchor=CENTER)
    admin_window.out_of_stock_tree.column("Original ID", width=80, anchor=CENTER)
    admin_window.out_of_stock_tree.column("Name", width=200, anchor=W)
    admin_window.out_of_stock_tree.column("Price", width=100, anchor=CENTER)
    admin_window.out_of_stock_tree.column("Category", width=150, anchor=W)
    admin_window.out_of_stock_tree.column("Date Out", width=180, anchor=CENTER)

    # Delete button for out of stock items
    oos_btn_frame = Frame(oos_table_frame, bg=CARD_BG)
    oos_btn_frame.pack(side=BOTTOM, fill=X, pady=10, padx=20)

    Label(
        oos_btn_frame,
        text="Select items to permanently remove from records",
        font=("Segoe UI", 9),
        bg=CARD_BG,
        fg="#7F8C8D",
    ).pack(side=LEFT)

    def delete_out_of_stock_items():
        selected = admin_window.out_of_stock_tree.selection()
        if not selected:
            messagebox.showwarning(
                "Selection", "Please select item(s) to delete", parent=admin_window
            )
            return

        items_to_delete = []
        for sel in selected:
            item = admin_window.out_of_stock_tree.item(sel)
            values = item["values"]
            item_id = values[0]
            name = values[2]
            items_to_delete.append((item_id, name))

        if len(items_to_delete) == 1:
            message = f"Are you sure you want to permanently delete '{items_to_delete[0][1]}' from records?"
        else:
            message = f"Are you sure you want to permanently delete {len(items_to_delete)} items from records?"

        if messagebox.askyesno("Delete Items", message, parent=admin_window):
            for item_id, name in items_to_delete:
                cur.execute("DELETE FROM out_of_stock WHERE id = ?", (item_id,))

            conn.commit()
            admin_load_out_of_stock()

            if len(items_to_delete) == 1:
                messagebox.showinfo(
                    "Success", "Item deleted successfully!", parent=admin_window
                )
            else:
                messagebox.showinfo(
                    "Success",
                    f"{len(items_to_delete)} items deleted successfully!",
                    parent=admin_window,
                )

    def clear_out_of_stock():
        # Check if there are any items
        cur.execute("SELECT COUNT(*) FROM out_of_stock")
        count = cur.fetchone()[0]

        if count == 0:
            messagebox.showinfo(
                "No Items",
                "There are no out of stock items to clear",
                parent=admin_window,
            )
            return

        if messagebox.askyesno(
            "Clear All",
            f"Are you sure you want to permanently delete all {count} out of stock items?",
            parent=admin_window,
        ):
            cur.execute("DELETE FROM out_of_stock")
            conn.commit()
            admin_load_out_of_stock()
            messagebox.showinfo(
                "Success",
                f"All {count} items cleared successfully!",
                parent=admin_window,
            )

    Button(
        oos_btn_frame,
        text="🗑️ Delete Selected",
        command=delete_out_of_stock_items,
        bg=DANGER_COLOR,
        fg=TEXT_LIGHT,
        font=("Segoe UI", 10, "bold"),
        relief=FLAT,
        cursor="hand2",
        width=18,
        height=1,
        activebackground="#C0392B",
        activeforeground="white",
    ).pack(side=RIGHT, padx=(10, 0))

    Button(
        oos_btn_frame,
        text="🧹 Clear All",
        command=clear_out_of_stock,
        bg="#E67E22",  # Orange color
        fg=TEXT_LIGHT,
        font=("Segoe UI", 10, "bold"),
        relief=FLAT,
        cursor="hand2",
        width=15,
        height=1,
        activebackground="#D35400",
        activeforeground="white",
    ).pack(side=RIGHT)

    # Create canvas and scrollbar for scrollable settings
    settings_canvas = Canvas(settings_tab, bg=BG_COLOR, highlightthickness=0)
    settings_scrollbar = Scrollbar(
        settings_tab, orient="vertical", command=settings_canvas.yview
    )
    settings_scrollable_frame = Frame(settings_canvas, bg=BG_COLOR)

    settings_scrollable_frame.bind(
        "<Configure>",
        lambda e: settings_canvas.configure(scrollregion=settings_canvas.bbox("all")),
    )

    # Create window with dynamic width binding
    canvas_window = settings_canvas.create_window(
        (30, 30), window=settings_scrollable_frame, anchor="nw"
    )

    # Bind canvas width to scrollable frame width
    def configure_canvas_width(event):
        settings_canvas.itemconfig(canvas_window, width=event.width)

    settings_canvas.bind("<Configure>", configure_canvas_width)
    settings_canvas.configure(yscrollcommand=settings_scrollbar.set)

    settings_canvas.pack(side="left", fill="both", expand=True)
    settings_scrollbar.pack(side="right", fill="y")

    # Enable mouse wheel scrolling
    def _on_mousewheel(event):
        settings_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    settings_canvas.bind_all("<MouseWheel>", _on_mousewheel)

    # Settings form inside scrollable frame
    settings_form_frame = Frame(settings_scrollable_frame, bg=CARD_BG)
    settings_form_frame.pack(fill=BOTH, expand=True)

    Label(
        settings_form_frame,
        text="System Settings",
        font=("Segoe UI", 16, "bold"),
        bg=CARD_BG,
        fg=TEXT_DARK,
    ).pack(pady=(30, 20))

    # Printer Name
    Label(
        settings_form_frame,
        text="Printer Name",
        font=("Segoe UI", 11),
        bg=CARD_BG,
        fg=TEXT_DARK,
    ).pack(anchor=W, padx=40, pady=(10, 5))
    admin_window.admin_printer_entry = Entry(
        settings_form_frame,
        font=("Segoe UI", 12),
        relief=FLAT,
        bg="#F5F5F5",
        fg=TEXT_DARK,
        insertbackground=TEXT_DARK,
    )
    admin_window.admin_printer_entry.pack(fill=X, padx=40, ipady=10, pady=(0, 15))

    # Company Name
    Label(
        settings_form_frame,
        text="Company Name",
        font=("Segoe UI", 11),
        bg=CARD_BG,
        fg=TEXT_DARK,
    ).pack(anchor=W, padx=40, pady=(10, 5))
    admin_window.admin_company_entry = Entry(
        settings_form_frame,
        font=("Segoe UI", 12),
        relief=FLAT,
        bg="#F5F5F5",
        fg=TEXT_DARK,
        insertbackground=TEXT_DARK,
    )
    admin_window.admin_company_entry.pack(fill=X, padx=40, ipady=10, pady=(0, 15))

    # Address
    Label(
        settings_form_frame,
        text="Address",
        font=("Segoe UI", 11),
        bg=CARD_BG,
        fg=TEXT_DARK,
    ).pack(anchor=W, padx=40, pady=(10, 5))
    admin_window.admin_address_entry = Entry(
        settings_form_frame,
        font=("Segoe UI", 12),
        relief=FLAT,
        bg="#F5F5F5",
        fg=TEXT_DARK,
        insertbackground=TEXT_DARK,
    )
    admin_window.admin_address_entry.pack(fill=X, padx=40, ipady=10, pady=(0, 15))

    # Email
    Label(
        settings_form_frame,
        text="Email",
        font=("Segoe UI", 11),
        bg=CARD_BG,
        fg=TEXT_DARK,
    ).pack(anchor=W, padx=40, pady=(10, 5))
    admin_window.admin_email_entry = Entry(
        settings_form_frame,
        font=("Segoe UI", 12),
        relief=FLAT,
        bg="#F5F5F5",
        fg=TEXT_DARK,
        insertbackground=TEXT_DARK,
    )
    admin_window.admin_email_entry.pack(fill=X, padx=40, ipady=10, pady=(0, 15))

    # Admin Username
    Label(
        settings_form_frame,
        text="Admin Username",
        font=("Segoe UI", 11),
        bg=CARD_BG,
        fg=TEXT_DARK,
    ).pack(anchor=W, padx=40, pady=(10, 5))
    admin_window.admin_username_entry = Entry(
        settings_form_frame,
        font=("Segoe UI", 12),
        relief=FLAT,
        bg="#F5F5F5",
        fg=TEXT_DARK,
        insertbackground=TEXT_DARK,
    )
    admin_window.admin_username_entry.pack(fill=X, padx=40, ipady=10, pady=(0, 15))

    # Admin Password
    Label(
        settings_form_frame,
        text="Admin Password",
        font=("Segoe UI", 11),
        bg=CARD_BG,
        fg=TEXT_DARK,
    ).pack(anchor=W, padx=40, pady=(10, 5))
    admin_window.admin_password_entry = Entry(
        settings_form_frame,
        font=("Segoe UI", 12),
        relief=FLAT,
        bg="#F5F5F5",
        fg=TEXT_DARK,
        insertbackground=TEXT_DARK,
        show="*",
    )
    admin_window.admin_password_entry.pack(fill=X, padx=40, ipady=10, pady=(0, 30))

    def admin_save_settings():
        printer = admin_window.admin_printer_entry.get().strip()
        company = admin_window.admin_company_entry.get().strip()
        address = admin_window.admin_address_entry.get().strip()
        email = admin_window.admin_email_entry.get().strip()
        username = admin_window.admin_username_entry.get().strip()
        password = admin_window.admin_password_entry.get().strip()

        if not all([printer, company, address, email, username, password]):
            messagebox.showerror(
                "Error", "All fields are required", parent=admin_window
            )
            return

        cur.execute(
            """UPDATE settings SET printer_name = ?, company_name = ?, address = ?, email = ?, admin_username = ?, admin_password = ?
               WHERE id = 1""",
            (printer, company, address, email, username, password),
        )
        conn.commit()

        global PRINTER_NAME, COMPANY_NAME, ADDRESS, EMAIL, ADMIN_USERNAME, ADMIN_PASSWORD
        PRINTER_NAME, COMPANY_NAME, ADDRESS, EMAIL, ADMIN_USERNAME, ADMIN_PASSWORD = (
            load_settings()
        )

        messagebox.showinfo(
            "Success", "Settings saved successfully!", parent=admin_window
        )

    ModernButton(
        settings_form_frame,
        "Save Settings",
        admin_save_settings,
        SUCCESS_COLOR,
        TEXT_LIGHT,
        width=200,
        height=50,
    ).pack(pady=20)

    # Load admin data functions
    def admin_search_inventory(event=None):
        query = admin_window.search_admin_entry.get().strip().lower()

        for item in admin_window.admin_items_tree.get_children():
            admin_window.admin_items_tree.delete(item)

        if query:
            cur.execute(
                "SELECT id, name, price, quantity, category FROM inventory WHERE LOWER(name) LIKE ? OR LOWER(category) LIKE ? ORDER BY category, name",
                (f"%{query}%", f"%{query}%"),
            )
        else:
            cur.execute(
                "SELECT id, name, price, quantity, category FROM inventory ORDER BY category, name"
            )

        for id, n, p, q, cat in cur.fetchall():
            admin_window.admin_items_tree.insert(
                "",
                END,
                values=(id, n, f"${p:.2f}", q, cat or "General"),
                tags=("item",),
            )

    def admin_load_history():
        for item in admin_window.history_tree.get_children():
            admin_window.history_tree.delete(item)

        cur.execute(
            "SELECT ticket_number, date_time, total, items FROM receipts ORDER BY id DESC"
        )
        for ticket, dt, total, items in cur.fetchall():
            dt_obj = datetime.strptime(dt, "%Y-%m-%d %H:%M:%S")
            formatted_dt = dt_obj.strftime("%m/%d/%Y %I:%M %p")

            admin_window.history_tree.insert(
                "",
                END,
                values=(f"#{ticket}", formatted_dt, f"${total:.2f}", items or "N/A"),
            )

    def admin_search_history(event=None):
        query = admin_window.search_hist_entry.get().strip().lower()

        for item in admin_window.history_tree.get_children():
            admin_window.history_tree.delete(item)

        if query:
            cur.execute(
                """SELECT ticket_number, date_time, total, items FROM receipts 
                   WHERE CAST(ticket_number AS TEXT) LIKE ? OR items LIKE ?
                   ORDER BY id DESC""",
                (f"%{query}%", f"%{query}%"),
            )
        else:
            cur.execute(
                "SELECT ticket_number, date_time, total, items FROM receipts ORDER BY id DESC"
            )

        for ticket, dt, total, items in cur.fetchall():
            dt_obj = datetime.strptime(dt, "%Y-%m-%d %H:%M:%S")
            formatted_dt = dt_obj.strftime("%m/%d/%Y %I:%M %p")
            admin_window.history_tree.insert(
                "",
                END,
                values=(f"#{ticket}", formatted_dt, f"${total:.2f}", items or "N/A"),
            )

    def admin_load_settings_form():
        printer, company, addr, mail, username, password = load_settings()

        admin_window.admin_printer_entry.delete(0, END)
        admin_window.admin_printer_entry.insert(0, printer)

        admin_window.admin_company_entry.delete(0, END)
        admin_window.admin_company_entry.insert(0, company)

        admin_window.admin_address_entry.delete(0, END)
        admin_window.admin_address_entry.insert(0, addr)

        admin_window.admin_email_entry.delete(0, END)
        admin_window.admin_email_entry.insert(0, mail)

        admin_window.admin_username_entry.delete(0, END)
        admin_window.admin_username_entry.insert(0, username)

        admin_window.admin_password_entry.delete(0, END)
        admin_window.admin_password_entry.insert(0, password)

    # Bind search events
    admin_window.search_admin_entry.bind("<KeyRelease>", admin_search_inventory)
    admin_window.search_hist_entry.bind("<KeyRelease>", admin_search_history)

    # Load initial data
    admin_load_inventory()
    admin_load_history()
    admin_load_settings_form()
    admin_load_out_of_stock()
    admin_load_cashiers()

    # Check for any out of stock items on window open
    check_and_move_out_of_stock()


# ================= USER LAYOUT =================

# Left Sidebar
sidebar = Frame(root, bg=SIDEBAR_COLOR, width=300)
sidebar.pack(side=LEFT, fill=Y)
sidebar.pack_propagate(False)

# Logo/Title
title_frame = Frame(sidebar, bg=SIDEBAR_COLOR)
title_frame.pack(pady=30)

Label(
    title_frame,
    text="ENTRACTE",
    font=("Segoe UI", 32, "bold"),
    bg=SIDEBAR_COLOR,
    fg=TEXT_LIGHT,
).pack()
Label(
    title_frame,
    text="SYSTEMS",
    font=("Segoe UI", 16),
    bg=SIDEBAR_COLOR,
    fg=ACCENT_COLOR,
).pack()

# Settings and Admin Buttons
button_section = Frame(sidebar, bg=SIDEBAR_COLOR)
button_section.pack(side=BOTTOM, pady=20, padx=20, fill=X)

# Settings Button
settings_btn = ModernButton(
    button_section,
    "⚙️ Settings",
    open_user_settings,
    "#95A5A6",
    TEXT_LIGHT,
    width=260,
    height=50,
)
settings_btn.pack(pady=(0, 10))

# Admin Login Button
admin_btn = ModernButton(
    button_section,
    "🔐 Admin Login",
    open_admin_panel,
    ACCENT_COLOR,
    TEXT_LIGHT,
    width=260,
    height=50,
)
admin_btn.pack()

# ================= POS PAGE =================
pos_frame = Frame(root, bg=BG_COLOR)
pos_frame.pack(side=LEFT, fill=BOTH, expand=True, padx=20, pady=20)

# Top Bar
top_bar = Frame(pos_frame, bg=BG_COLOR)
top_bar.pack(fill=X, pady=(0, 20))

Label(
    top_bar, text="Inventory", font=("Segoe UI", 20, "bold"), bg=BG_COLOR, fg=TEXT_DARK
).pack(side=LEFT)

# Search
search_frame = Frame(
    top_bar,
    bg=CARD_BG,
    relief=SOLID,
    bd=1,
    highlightthickness=1,
    highlightbackground="#BDC3C7",
)
search_frame.pack(side=RIGHT)

search_entry = Entry(
    search_frame,
    font=("Segoe UI", 11),
    relief=FLAT,
    bg=CARD_BG,
    fg=TEXT_DARK,
    width=25,
    bd=0,
)
search_entry.pack(side=LEFT, padx=10, pady=8)
search_entry.bind("<KeyRelease>", search_inventory)

Label(search_frame, text="🔍", font=("Segoe UI", 14), bg=CARD_BG).pack(
    side=LEFT, padx=(0, 10)
)

# Inventory Table
inventory_frame = Frame(pos_frame, bg=CARD_BG, relief=FLAT, bd=0)
inventory_frame.pack(side=LEFT, fill=BOTH, expand=True, padx=(0, 10))

style = ttk.Style()
style.theme_use("clam")
style.configure(
    "Treeview",
    background=CARD_BG,
    foreground=TEXT_DARK,
    fieldbackground=CARD_BG,
    borderwidth=0,
    font=("Segoe UI", 10),
    rowheight=25,
)
style.configure(
    "Treeview.Heading",
    background=SIDEBAR_COLOR,
    foreground=TEXT_LIGHT,
    font=("Segoe UI", 11, "bold"),
    borderwidth=0,
)
style.map("Treeview", background=[("selected", ACCENT_COLOR)])

items_scroll = Scrollbar(inventory_frame)
items_scroll.pack(side=RIGHT, fill=Y)

items_tree = ttk.Treeview(
    inventory_frame,
    columns=("ID", "Name", "Price", "Stock", "Category"),
    show="headings",
    yscrollcommand=items_scroll.set,
    height=27,
)
items_tree.pack(fill=BOTH, expand=True)
items_scroll.config(command=items_tree.yview)

items_tree.heading("ID", text="ID")
items_tree.heading("Name", text="Product Name")
items_tree.heading("Price", text="Price")
items_tree.heading("Stock", text="Stock")
items_tree.heading("Category", text="Category")

items_tree.column("ID", width=50, anchor=CENTER)
items_tree.column("Name", width=180, anchor=W)
items_tree.column("Price", width=80, anchor=CENTER)
items_tree.column("Stock", width=80, anchor=CENTER)
items_tree.column("Category", width=120, anchor=W)

# Cart Section
cart_section = Frame(pos_frame, bg=CARD_BG, relief=FLAT, width=400)
cart_section.pack(side=LEFT, fill=BOTH, padx=(10, 0))
cart_section.pack_propagate(False)

# Cart Header
cart_header = Frame(cart_section, bg=SIDEBAR_COLOR)
cart_header.pack(fill=X)

Label(
    cart_header,
    text="CART",
    font=("Segoe UI", 16, "bold"),
    bg=SIDEBAR_COLOR,
    fg=TEXT_LIGHT,
).pack(pady=15)

# Cart Buttons
cart_btn_frame = Frame(cart_section, bg=CARD_BG)
cart_btn_frame.pack(pady=15)

add_cart_btn = ModernButton(
    cart_btn_frame,
    "Add to Cart",
    add_to_cart,
    ACCENT_COLOR,
    TEXT_LIGHT,
    width=120,
    height=40,
)
add_cart_btn.pack(side=LEFT, padx=5)

remove_cart_btn = ModernButton(
    cart_btn_frame,
    "Remove",
    remove_from_cart,
    DANGER_COLOR,
    TEXT_LIGHT,
    width=120,
    height=40,
)
remove_cart_btn.pack(side=LEFT, padx=5)

clear_cart_btn = ModernButton(
    cart_btn_frame, "Clear", clear_cart, "#95A5A6", TEXT_LIGHT, width=120, height=40
)
clear_cart_btn.pack(side=LEFT, padx=5)

# Cart List
cart_scroll = Scrollbar(cart_section)
cart_scroll.pack(side=RIGHT, fill=Y, padx=(0, 10))

cart_tree = ttk.Treeview(
    cart_section,
    columns=("Item", "Price"),
    show="headings",
    yscrollcommand=cart_scroll.set,
    height=12,
)
cart_tree.pack(fill=BOTH, expand=True, padx=10)
cart_scroll.config(command=cart_tree.yview)

cart_tree.heading("Item", text="Item")
cart_tree.heading("Price", text="Price")

cart_tree.column("Item", width=250, anchor=W)
cart_tree.column("Price", width=100, anchor=CENTER)

# Total Section
total_frame = Frame(cart_section, bg=CARD_BG)
total_frame.pack(fill=X, pady=15, padx=10)

Label(
    total_frame, text="TOTAL:", font=("Segoe UI", 16, "bold"), bg=CARD_BG, fg=TEXT_DARK
).pack(side=LEFT)

total_label = Label(
    total_frame,
    text="$0.00",
    font=("Segoe UI", 24, "bold"),
    bg=CARD_BG,
    fg=SUCCESS_COLOR,
)
total_label.pack(side=RIGHT)

# Checkout Button
checkout_btn = ModernButton(
    cart_section,
    "PRINT RECEIPT",
    print_receipt,
    SUCCESS_COLOR,
    TEXT_LIGHT,
    width=370,
    height=50,
)
checkout_btn.pack(pady=15)

# Load initial data
load_pos_inventory()

root.mainloop()
