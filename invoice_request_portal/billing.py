import html
import pandas, os, smtplib, io, ssl
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Font, Border, Side
from openpyxl.utils.dataframe import dataframe_to_rows
from .models import InventoryDetails

from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders

def export_billing_file(requester=None,
                        department=None,
                        orders_details_dataframe=None,
                        billing_address=None,
                        delivery_address=None,
                        customer_name=None,
                        point_of_contact=None,
                        contact_no=None,
                        pic_email_address=None,
                        requester_email=None,
                        serial_number=None,
                        customer_code=None,
                        remark=None,
                        below_threshold_items=None):

    # Load inventory from database via ORM (works with any Django-supported DB engine)
    database_dataframe = pandas.DataFrame(list(
        InventoryDetails.objects.all().values(
            'display_product_name', 'code', 'product_name', 'qom', 'uom', 'price_list'
        )
    ))

    # Set up variables required
    sales_data_dict = {"No":[], "ITEM CODE":[],"DESCRIPTION":[], "PACKING":[], "QTY":[],"UOM":[],"UNIT PRICE":[],"AMOUNT":[], "PRICE LIST":[]}
    num = 1
    today_date_with_slash = timezone.localtime(timezone.now()).strftime("%d/%m/%y")
    thin_line = Side(border_style="thin")
    columns_bold = ["C7", "B9", "B15", "A23", "B23", "C23", "D23", "E23", "F23" ,"G23" ,"H23" ,"I23"]
    columns_underline = ["C9", "H9", "H11", "H13", "C15", "H15", "H17", "H19","H21", "C21", "A23", "B23", "C23", "D23", "E23", "F23" ,"G23" ,"H23" ,"I23"]
    total_ctn_qty = 0
    # Convert sku to code and count the output
    for (orders_index, orders_rows) in orders_details_dataframe.iterrows():
        database_rows = database_dataframe.loc[database_dataframe['display_product_name'].str.strip() == orders_rows["product_name"].strip()]
        num_splits = len(database_rows)
        # A requested item priced at 0 is free-of-charge, so the price list shown
        # on the invoice should say so instead of the product's normal price list.
        price_list_value = "FOC" if orders_rows["unit_price"] == 0 else None

        for filtered_database_index, filtered_database_row in database_rows.iterrows():
            bd_code = filtered_database_row["code"]
            effective_price_list = price_list_value or filtered_database_row["price_list"]

            # Calculate proportional amount (Price divided by number of items in bundle)
            proportional_amount = orders_rows["amount"] / num_splits
            total_qty = orders_rows["qty"] * filtered_database_row["qom"]
            total_ctn_qty += total_qty
            if bd_code in sales_data_dict["ITEM CODE"]:
                found = False
                product_indexes = [i for (i,x) in enumerate(sales_data_dict["ITEM CODE"]) if x == bd_code]
                for index in product_indexes:
                    # Only merge into an existing line if the price list matches too —
                    # otherwise the same item at two different prices (e.g. $0 and $50)
                    # would collapse into one line with a misleading price list label.
                    if (filtered_database_row["uom"] == sales_data_dict["UOM"][index]
                            and effective_price_list == sales_data_dict["PRICE LIST"][index]):
                        found = True
                        sales_data_dict["QTY"][index] += total_qty
                        sales_data_dict["AMOUNT"][index] += proportional_amount
                        break

                if not found:
                    sales_data_dict["No"].append(num)
                    num += 1
                    sales_data_dict["ITEM CODE"].append(bd_code)
                    sales_data_dict["DESCRIPTION"].append(filtered_database_row["product_name"])
                    sales_data_dict["PACKING"].append("")
                    sales_data_dict["UOM"].append(filtered_database_row["uom"])
                    sales_data_dict["QTY"].append(total_qty)
                    sales_data_dict["AMOUNT"].append(proportional_amount)
                    sales_data_dict["PRICE LIST"].append(effective_price_list)
            else:
                sales_data_dict["No"].append(num)
                num +=1
                sales_data_dict["ITEM CODE"].append(bd_code)
                sales_data_dict["DESCRIPTION"].append(filtered_database_row["product_name"])
                sales_data_dict["PACKING"].append("")
                sales_data_dict["UOM"].append(filtered_database_row["uom"])
                sales_data_dict["QTY"].append(total_qty)
                sales_data_dict["AMOUNT"].append(proportional_amount)
                sales_data_dict["PRICE LIST"].append(effective_price_list)

    sales_data_dict["AMOUNT"] = [float(amount) for amount in sales_data_dict["AMOUNT"]] 
    for i in range(len(sales_data_dict["AMOUNT"])):
        sales_data_dict["UNIT PRICE"].append(sales_data_dict["AMOUNT"][i]/sales_data_dict["QTY"][i])
    sales_data_dict_df = pandas.DataFrame(sales_data_dict)
    
    wb = Workbook()
    ws = wb["Sheet"]
    ws.title = "IMPORT_SHEET"
    ws["C7"] = department
    ws["B9"] = "BILL TO:"
    ws["C9"] = customer_code
    ws["C10"] = customer_name
    ws["C11"] = billing_address
    ws["G9"] = "PO NO :"
    ws["H11"] = serial_number
    ws["G11"] = "REF NO :"
    ws["G13"] = "CONTACT PERSON :"
    ws["H13"] = point_of_contact
    ws["B15"] = "DELIVERY PLACE :"
    ws["C15"] = customer_code
    ws["C16"] = delivery_address
    ws["G15"] = "CONTACT NO :"
    ws["H15"] = contact_no
    ws["G17"] = "TERMS :"
    ws["H17"] = "Credit"
    ws["G19"] = "SALES PERSON CODE :"
    ws["B21"] = "Date/Time of Delivery :"
    ws["C21"] = today_date_with_slash
    ws["G21"] = "Total Ctns:"
    ws["H21"] = total_ctn_qty

    # Import dataframe of billing details
    for row_index, row in enumerate(dataframe_to_rows(sales_data_dict_df, index=False, header=True), 23):
        for column_index, value in enumerate(row,1):
            ws.cell(row=row_index, column=column_index, value=value)

    row_index += 1
    ws.cell(row=row_index, column=7, value="SubTotal :")
    ws.cell(row=row_index, column=8, value=f"=sum(H24:H{row_index - 1})")

    row_index += 1
    ws.cell(row=row_index, column=2, value="Remarks :")
    ws.cell(row=row_index, column=3, value="")
    columns_bold.append(f"B{row_index}")
    columns_bold.append(f"C{row_index}")
    ws.cell(row=row_index, column=7, value="Order Discount :")
    ws.cell(row=row_index, column=8, value=0)

    row_index += 1
    ws.cell(row=row_index, column=7, value="Total :")
    ws.cell(row=row_index, column=8, value=f"=H{row_index - 2}")

    row_index += 1
    ws.cell(row=row_index, column=7, value="Add GST :")
    ws.cell(row=row_index, column=8, value=f"=H{row_index - 1}*0.09")

    row_index += 1
    ws.cell(row=row_index, column=7, value="Grand Total:")
    ws.cell(row=row_index, column=8, value=f"=H{row_index - 2}+H{row_index-1}")

    row_index += 8 
    ws.cell(row=row_index, column=2, value="Prepare by :")
    ws.cell(row=row_index, column=3, value=requester)
    columns_underline.append(f"C{row_index}")
    ws.cell(row=row_index, column=7, value="Approved By : ")
    columns_underline.append(f"H{row_index}")

    row_index += 2
    ws.cell(row=row_index, column=2, value="Date :")
    ws.cell(row=row_index, column=3, value=today_date_with_slash)
    columns_underline.append(f"C{row_index}")


    for column in columns_bold:
        ws[column].font = Font(bold=True)
    for column in columns_underline:
        ws[column].border = Border(bottom=thin_line)

    # Send email
    sender = os.environ.get("sender_email")
    password = os.environ.get("app_password")
    # The requester always receives a copy, regardless of their department's
    # buddy system setting.
    receiver_parts = [os.environ.get("receiver_email"), requester_email]
    receiver = ", ".join(part for part in receiver_parts if part)
    cc = pic_email_address

    msg = MIMEMultipart()
    msg['From'] = sender
    msg['To'] = receiver
    if cc:
        msg['Cc'] = cc
    msg['Subject'] = f'Invoice Request - {serial_number}'

    def esc(value):
        return html.escape(str(value)) if value is not None else ''

    price_alert_html = ''
    if below_threshold_items:
        items_html = '<br>'.join(
            f"- {esc(item['product_name'])}: ${esc(item['unit_price'])} (default ${esc(item['default_price'])})"
            for item in below_threshold_items
        )
        price_alert_html = (
            'Price Alert: the following item(s) were priced below the default price '
            f"and are cc'd to the head of department for review:</b><br>{items_html}<br><br>"
        )

    msg.attach(MIMEText(
        f'<strong>Department: {esc(department)}</strong><br><br>'
        f'<strong>Total Ctn: {esc(total_ctn_qty)}</strong><br><br>'
        f'<strong>Customer Code: {esc(customer_code)}</strong><br><br>'
        f'<strong>Delivery Address: {esc(delivery_address)}</strong><br><br>'
        f'<strong>Remark: {esc(remark)}</strong><br><br><br>'
        f'{price_alert_html}',
        'html'))

    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    part = MIMEBase('application', 'octet-stream')
    part.set_payload(buffer.read())
    encoders.encode_base64(part)
    part.add_header("Content-Disposition", "attachment", filename=f"{serial_number}.xlsx")
    msg.attach(part)

    # receiver can itself be a comma-joined string (env receiver + requester),
    # so it needs splitting into individual addresses just like cc does —
    # otherwise smtplib treats it as one malformed recipient and silently
    # drops it instead of delivering to anyone in it.
    all_recipients = (
        [addr.strip() for addr in receiver.split(',') if addr.strip()]
        + [addr.strip() for addr in cc.split(',') if addr.strip()]
    )
    with smtplib.SMTP("smtp.gmail.com", 587) as server:
        server.starttls(context=ssl.create_default_context())
        server.login(sender, password)
        server.sendmail(sender, all_recipients, msg.as_string())
