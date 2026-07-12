import os
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
from django.http import HttpResponse

try:
    from db import (
        employees_col, departments_col, attendance_col, payroll_col, payslips_col,
        get_next_id, serialize_doc, serialize_docs
    )
except ImportError:
    from .db import (
        employees_col, departments_col, attendance_col, payroll_col, payslips_col,
        get_next_id, serialize_doc, serialize_docs
    )

# Helper function to sync department employee counts
def sync_department_counts():
    try:
        departments = list(departments_col.find({}))
        for dept in departments:
            name = dept.get("department_name")
            if name:
                count = employees_col.count_documents({"department": name})
                departments_col.update_one(
                    {"department_id": dept["department_id"]},
                    {"$set": {"total_employees": count}}
                )
    except Exception as e:
        print("Error syncing department counts:", e)

# =====================================================================
# MODULE 1: EMPLOYEE MANAGEMENT API
# =====================================================================

@api_view(['POST'])
def add_employee(request):
    """
    POST /employees/add/
    """
    data = request.data
    required_fields = ['full_name', 'email', 'phone', 'department', 'designation', 'joining_date', 'salary']
    
    # Validation
    for field in required_fields:
        if field not in data or data[field] is None or not str(data[field]).strip():
            return Response({"error": f"Field '{field}' is required."}, status=status.HTTP_400_BAD_REQUEST)

    # Check email uniqueness
    email = str(data['email']).strip().lower()
    if employees_col.find_one({"email": email}):
        return Response({"error": "Employee with this email already exists."}, status=status.HTTP_400_BAD_REQUEST)

    # Handle numeric fields
    try:
        salary = float(data['salary'])
    except ValueError:
        return Response({"error": "Salary must be a number."}, status=status.HTTP_400_BAD_REQUEST)

    employee_id = data.get('employee_id')
    if employee_id is None:
        employee_id = get_next_id(employees_col, 'employee_id', start_id=101)
    else:
        try:
            employee_id = int(employee_id)
        except ValueError:
            return Response({"error": "employee_id must be an integer."}, status=status.HTTP_400_BAD_REQUEST)
        if employees_col.find_one({"employee_id": employee_id}):
            return Response({"error": f"Employee with ID {employee_id} already exists."}, status=status.HTTP_400_BAD_REQUEST)

    # Allow custom password, default to phone
    password = data.get('password', data['phone']).strip()

    new_employee = {
        "employee_id": employee_id,
        "full_name": str(data['full_name']).strip(),
        "email": email,
        "phone": str(data['phone']).strip(),
        "department": str(data['department']).strip(),
        "designation": str(data['designation']).strip(),
        "joining_date": str(data['joining_date']).strip(),
        "salary": salary,
        "password": password
    }

    employees_col.insert_one(new_employee)
    sync_department_counts()
    return Response(serialize_doc(new_employee), status=status.HTTP_201_CREATED)


@api_view(['GET'])
def get_employees(request):
    """
    GET /employees/
    Supports query parameters:
      - email: to filter by email
      - password: to validate login
      - employee_id: filter by specific employee id
    """
    query = {}
    email = request.query_params.get('email')
    password = request.query_params.get('password')
    emp_id = request.query_params.get('employee_id')

    if email:
        query['email'] = email.strip().lower()
    if password:
        query['password'] = password.strip()
    if emp_id:
        try:
            query['employee_id'] = int(emp_id)
        except ValueError:
            return Response({"error": "employee_id must be an integer."}, status=status.HTTP_400_BAD_REQUEST)

    employees = list(employees_col.find(query))
    return Response(serialize_docs(employees), status=status.HTTP_200_OK)


@api_view(['PUT'])
def update_employee(request, id):
    """
    PUT /employees/update/<id>/
    """
    employee = employees_col.find_one({"employee_id": id})
    if not employee:
        return Response({"error": "Employee not found."}, status=status.HTTP_404_NOT_FOUND)

    data = request.data
    updates = {}
    
    # Handle fields
    string_fields = ['full_name', 'email', 'phone', 'department', 'designation', 'joining_date', 'password']
    for field in string_fields:
        if field in data and data[field] is not None:
            val = str(data[field]).strip()
            if val:
                if field == 'email':
                    val = val.lower()
                    existing = employees_col.find_one({"email": val})
                    if existing and existing['employee_id'] != id:
                        return Response({"error": "Email already in use by another employee."}, status=status.HTTP_400_BAD_REQUEST)
                updates[field] = val

    if 'salary' in data and data['salary'] is not None:
        try:
            updates['salary'] = float(data['salary'])
        except ValueError:
            return Response({"error": "Salary must be a number."}, status=status.HTTP_400_BAD_REQUEST)

    if not updates:
        return Response({"error": "No update fields provided."}, status=status.HTTP_400_BAD_REQUEST)

    employees_col.update_one({"employee_id": id}, {"$set": updates})
    sync_department_counts()
    updated_employee = employees_col.find_one({"employee_id": id})
    return Response(serialize_doc(updated_employee), status=status.HTTP_200_OK)


@api_view(['DELETE'])
def delete_employee(request, id):
    """
    DELETE /employees/delete/<id>/
    """
    result = employees_col.delete_one({"employee_id": id})
    if result.deleted_count == 0:
        return Response({"error": "Employee not found."}, status=status.HTTP_404_NOT_FOUND)
    
    sync_department_counts()
    return Response({"message": f"Employee with ID {id} has been deleted successfully."}, status=status.HTTP_200_OK)


# =====================================================================
# MODULE 2: DEPARTMENT MANAGEMENT API
# =====================================================================

@api_view(['POST'])
def add_department(request):
    """
    POST /departments/add/
    """
    data = request.data
    required_fields = ['department_name', 'manager_name', 'location']
    
    for field in required_fields:
        if field not in data or data[field] is None or not str(data[field]).strip():
            return Response({"error": f"Field '{field}' is required."}, status=status.HTTP_400_BAD_REQUEST)

    name = str(data['department_name']).strip()
    if departments_col.find_one({"department_name": name}):
        return Response({"error": "Department with this name already exists."}, status=status.HTTP_400_BAD_REQUEST)

    dept_id = data.get('department_id')
    if dept_id is None:
        dept_id = get_next_id(departments_col, 'department_id', start_id=201)
    else:
        try:
            dept_id = int(dept_id)
        except ValueError:
            return Response({"error": "department_id must be an integer."}, status=status.HTTP_400_BAD_REQUEST)
        if departments_col.find_one({"department_id": dept_id}):
            return Response({"error": f"Department with ID {dept_id} already exists."}, status=status.HTTP_400_BAD_REQUEST)

    # Initial employee count in department
    total_employees = employees_col.count_documents({"department": name})

    new_dept = {
        "department_id": dept_id,
        "department_name": name,
        "manager_name": str(data['manager_name']).strip(),
        "total_employees": total_employees,
        "location": str(data['location']).strip()
    }

    departments_col.insert_one(new_dept)
    return Response(serialize_doc(new_dept), status=status.HTTP_201_CREATED)


@api_view(['GET'])
def get_departments(request):
    """
    GET /departments/
    """
    # Always sync counts before retrieving
    sync_department_counts()
    
    query = {}
    dept_id = request.query_params.get('department_id')
    if dept_id:
        try:
            query['department_id'] = int(dept_id)
        except ValueError:
            return Response({"error": "department_id must be an integer."}, status=status.HTTP_400_BAD_REQUEST)

    departments = list(departments_col.find(query))
    return Response(serialize_docs(departments), status=status.HTTP_200_OK)


@api_view(['PUT'])
def update_department(request, id):
    """
    PUT /departments/update/<id>/
    """
    dept = departments_col.find_one({"department_id": id})
    if not dept:
        return Response({"error": "Department not found."}, status=status.HTTP_404_NOT_FOUND)

    data = request.data
    updates = {}

    string_fields = ['department_name', 'manager_name', 'location']
    for field in string_fields:
        if field in data and data[field] is not None:
            val = str(data[field]).strip()
            if val:
                if field == 'department_name':
                    existing = departments_col.find_one({"department_name": val})
                    if existing and existing['department_id'] != id:
                        return Response({"error": "Department name already in use by another department."}, status=status.HTTP_400_BAD_REQUEST)
                    # If renaming, update employees' department values
                    old_name = dept.get("department_name")
                    if old_name and old_name != val:
                        employees_col.update_many({"department": old_name}, {"$set": {"department": val}})
                updates[field] = val

    if not updates:
        return Response({"error": "No update fields provided."}, status=status.HTTP_400_BAD_REQUEST)

    departments_col.update_one({"department_id": id}, {"$set": updates})
    sync_department_counts()
    updated_dept = departments_col.find_one({"department_id": id})
    return Response(serialize_doc(updated_dept), status=status.HTTP_200_OK)


@api_view(['DELETE'])
def delete_department(request, id):
    """
    DELETE /departments/delete/<id>/
    """
    result = departments_col.delete_one({"department_id": id})
    if result.deleted_count == 0:
        return Response({"error": "Department not found."}, status=status.HTTP_404_NOT_FOUND)
    
    return Response({"message": f"Department with ID {id} has been deleted successfully."}, status=status.HTTP_200_OK)


# =====================================================================
# MODULE 3: ATTENDANCE MANAGEMENT API
# =====================================================================

@api_view(['POST'])
def add_attendance(request):
    """
    POST /attendance/add/
    """
    data = request.data
    required_fields = ['employee_name', 'attendance_date', 'check_in', 'check_out', 'status']

    for field in required_fields:
        if field not in data or data[field] is None or not str(data[field]).strip():
            return Response({"error": f"Field '{field}' is required."}, status=status.HTTP_400_BAD_REQUEST)

    status_val = str(data['status']).strip()
    if status_val not in ['Present', 'Absent', 'Leave']:
        return Response({"error": "Status must be 'Present', 'Absent', or 'Leave'."}, status=status.HTTP_400_BAD_REQUEST)

    attendance_id = data.get('attendance_id')
    if attendance_id is None:
        attendance_id = get_next_id(attendance_col, 'attendance_id', start_id=301)
    else:
        try:
            attendance_id = int(attendance_id)
        except ValueError:
            return Response({"error": "attendance_id must be an integer."}, status=status.HTTP_400_BAD_REQUEST)
        if attendance_col.find_one({"attendance_id": attendance_id}):
            return Response({"error": f"Attendance with ID {attendance_id} already exists."}, status=status.HTTP_400_BAD_REQUEST)

    new_attendance = {
        "attendance_id": attendance_id,
        "employee_name": str(data['employee_name']).strip(),
        "attendance_date": str(data['attendance_date']).strip(),
        "check_in": str(data['check_in']).strip(),
        "check_out": str(data['check_out']).strip(),
        "status": status_val
    }

    attendance_col.insert_one(new_attendance)
    return Response(serialize_doc(new_attendance), status=status.HTTP_201_CREATED)


@api_view(['GET'])
def get_attendance(request):
    """
    GET /attendance/
    """
    query = {}
    emp_name = request.query_params.get('employee_name')
    if emp_name:
        query['employee_name'] = emp_name.strip()

    attendance_list = list(attendance_col.find(query))
    return Response(serialize_docs(attendance_list), status=status.HTTP_200_OK)


@api_view(['PUT'])
def update_attendance(request, id):
    """
    PUT /attendance/update/<id>/
    """
    attendance = attendance_col.find_one({"attendance_id": id})
    if not attendance:
        return Response({"error": "Attendance record not found."}, status=status.HTTP_404_NOT_FOUND)

    data = request.data
    updates = {}

    string_fields = ['employee_name', 'attendance_date', 'check_in', 'check_out', 'status']
    for field in string_fields:
        if field in data and data[field] is not None:
            val = str(data[field]).strip()
            if val:
                if field == 'status' and val not in ['Present', 'Absent', 'Leave']:
                    return Response({"error": "Status must be 'Present', 'Absent', or 'Leave'."}, status=status.HTTP_400_BAD_REQUEST)
                updates[field] = val

    if not updates:
        return Response({"error": "No update fields provided."}, status=status.HTTP_400_BAD_REQUEST)

    attendance_col.update_one({"attendance_id": id}, {"$set": updates})
    updated_attendance = attendance_col.find_one({"attendance_id": id})
    return Response(serialize_doc(updated_attendance), status=status.HTTP_200_OK)


@api_view(['DELETE'])
def delete_attendance(request, id):
    """
    DELETE /attendance/delete/<id>/
    """
    result = attendance_col.delete_one({"attendance_id": id})
    if result.deleted_count == 0:
        return Response({"error": "Attendance record not found."}, status=status.HTTP_404_NOT_FOUND)
    
    return Response({"message": f"Attendance record with ID {id} has been deleted successfully."}, status=status.HTTP_200_OK)


# =====================================================================
# MODULE 4: PAYROLL MANAGEMENT API
# =====================================================================

@api_view(['POST'])
def add_payroll(request):
    """
    POST /payroll/add/
    """
    data = request.data
    required_fields = ['employee_name', 'basic_salary', 'bonus', 'deductions', 'payment_month']

    for field in required_fields:
        if field not in data or data[field] is None or not str(data[field]).strip():
            return Response({"error": f"Field '{field}' is required."}, status=status.HTTP_400_BAD_REQUEST)

    try:
        basic_salary = float(data['basic_salary'])
        bonus = float(data['bonus'])
        deductions = float(data['deductions'])
    except ValueError:
        return Response({"error": "basic_salary, bonus, and deductions must be numbers."}, status=status.HTTP_400_BAD_REQUEST)

    payroll_id = data.get('payroll_id')
    if payroll_id is None:
        payroll_id = get_next_id(payroll_col, 'payroll_id', start_id=401)
    else:
        try:
            payroll_id = int(payroll_id)
        except ValueError:
            return Response({"error": "payroll_id must be an integer."}, status=status.HTTP_400_BAD_REQUEST)
        if payroll_col.find_one({"payroll_id": payroll_id}):
            return Response({"error": f"Payroll record with ID {payroll_id} already exists."}, status=status.HTTP_400_BAD_REQUEST)

    net_salary = basic_salary + bonus - deductions

    new_payroll = {
        "payroll_id": payroll_id,
        "employee_name": str(data['employee_name']).strip(),
        "basic_salary": basic_salary,
        "bonus": bonus,
        "deductions": deductions,
        "net_salary": net_salary,
        "payment_month": str(data['payment_month']).strip()
    }

    payroll_col.insert_one(new_payroll)
    return Response(serialize_doc(new_payroll), status=status.HTTP_201_CREATED)


@api_view(['GET'])
def get_payroll(request):
    """
    GET /payroll/
    """
    query = {}
    emp_name = request.query_params.get('employee_name')
    if emp_name:
        query['employee_name'] = emp_name.strip()

    payroll_list = list(payroll_col.find(query))
    return Response(serialize_docs(payroll_list), status=status.HTTP_200_OK)


@api_view(['PUT'])
def update_payroll(request, id):
    """
    PUT /payroll/update/<id>/
    """
    payroll = payroll_col.find_one({"payroll_id": id})
    if not payroll:
        return Response({"error": "Payroll record not found."}, status=status.HTTP_404_NOT_FOUND)

    data = request.data
    updates = {}

    if 'employee_name' in data and data['employee_name'] is not None:
        updates['employee_name'] = str(data['employee_name']).strip()

    if 'payment_month' in data and data['payment_month'] is not None:
        updates['payment_month'] = str(data['payment_month']).strip()

    # Numeric updates
    numeric_changed = False
    basic_salary = payroll.get('basic_salary', 0)
    bonus = payroll.get('bonus', 0)
    deductions = payroll.get('deductions', 0)

    if 'basic_salary' in data and data['basic_salary'] is not None:
        try:
            basic_salary = float(data['basic_salary'])
            updates['basic_salary'] = basic_salary
            numeric_changed = True
        except ValueError:
            return Response({"error": "basic_salary must be a number."}, status=status.HTTP_400_BAD_REQUEST)

    if 'bonus' in data and data['bonus'] is not None:
        try:
            bonus = float(data['bonus'])
            updates['bonus'] = bonus
            numeric_changed = True
        except ValueError:
            return Response({"error": "bonus must be a number."}, status=status.HTTP_400_BAD_REQUEST)

    if 'deductions' in data and data['deductions'] is not None:
        try:
            deductions = float(data['deductions'])
            updates['deductions'] = deductions
            numeric_changed = True
        except ValueError:
            return Response({"error": "deductions must be a number."}, status=status.HTTP_400_BAD_REQUEST)

    if numeric_changed:
        updates['net_salary'] = basic_salary + bonus - deductions

    if not updates:
        return Response({"error": "No update fields provided."}, status=status.HTTP_400_BAD_REQUEST)

    payroll_col.update_one({"payroll_id": id}, {"$set": updates})
    updated_payroll = payroll_col.find_one({"payroll_id": id})
    return Response(serialize_doc(updated_payroll), status=status.HTTP_200_OK)


@api_view(['DELETE'])
def delete_payroll(request, id):
    """
    DELETE /payroll/delete/<id>/
    """
    result = payroll_col.delete_one({"payroll_id": id})
    if result.deleted_count == 0:
        return Response({"error": "Payroll record not found."}, status=status.HTTP_404_NOT_FOUND)
    
    return Response({"message": f"Payroll record with ID {id} has been deleted successfully."}, status=status.HTTP_200_OK)


# =====================================================================
# MODULE 5: SALARY SLIP (PAYSLIP) MANAGEMENT API
# =====================================================================

@api_view(['POST'])
def add_payslip(request):
    """
    POST /payslips/add/
    """
    data = request.data
    required_fields = ['employee_name', 'payment_date', 'payment_method', 'payment_status', 'remarks']

    for field in required_fields:
        if field not in data or data[field] is None or not str(data[field]).strip():
            return Response({"error": f"Field '{field}' is required."}, status=status.HTTP_400_BAD_REQUEST)

    method = str(data['payment_method']).strip()
    if method not in ['Bank Transfer', 'UPI', 'Cash']:
        return Response({"error": "payment_method must be 'Bank Transfer', 'UPI', or 'Cash'."}, status=status.HTTP_400_BAD_REQUEST)

    status_val = str(data['payment_status']).strip()
    if status_val not in ['Paid', 'Pending']:
        return Response({"error": "payment_status must be 'Paid' or 'Pending'."}, status=status.HTTP_400_BAD_REQUEST)

    payslip_id = data.get('payslip_id')
    if payslip_id is None:
        payslip_id = get_next_id(payslips_col, 'payslip_id', start_id=501)
    else:
        try:
            payslip_id = int(payslip_id)
        except ValueError:
            return Response({"error": "payslip_id must be an integer."}, status=status.HTTP_400_BAD_REQUEST)
        if payslips_col.find_one({"payslip_id": payslip_id}):
            return Response({"error": f"Payslip with ID {payslip_id} already exists."}, status=status.HTTP_400_BAD_REQUEST)

    new_payslip = {
        "payslip_id": payslip_id,
        "employee_name": str(data['employee_name']).strip(),
        "payment_date": str(data['payment_date']).strip(),
        "payment_method": method,
        "payment_status": status_val,
        "remarks": str(data['remarks']).strip()
    }

    payslips_col.insert_one(new_payslip)
    return Response(serialize_doc(new_payslip), status=status.HTTP_201_CREATED)


@api_view(['GET'])
def get_payslips(request):
    """
    GET /payslips/
    """
    query = {}
    emp_name = request.query_params.get('employee_name')
    if emp_name:
        query['employee_name'] = emp_name.strip()

    payslip_list = list(payslips_col.find(query))
    return Response(serialize_docs(payslip_list), status=status.HTTP_200_OK)


@api_view(['PUT'])
def update_payslip(request, id):
    """
    PUT /payslips/update/<id>/
    """
    payslip = payslips_col.find_one({"payslip_id": id})
    if not payslip:
        return Response({"error": "Payslip not found."}, status=status.HTTP_404_NOT_FOUND)

    data = request.data
    updates = {}

    string_fields = ['employee_name', 'payment_date', 'payment_method', 'payment_status', 'remarks']
    for field in string_fields:
        if field in data and data[field] is not None:
            val = str(data[field]).strip()
            if val:
                if field == 'payment_method' and val not in ['Bank Transfer', 'UPI', 'Cash']:
                    return Response({"error": "payment_method must be 'Bank Transfer', 'UPI', or 'Cash'."}, status=status.HTTP_400_BAD_REQUEST)
                if field == 'payment_status' and val not in ['Paid', 'Pending']:
                    return Response({"error": "payment_status must be 'Paid' or 'Pending'."}, status=status.HTTP_400_BAD_REQUEST)
                updates[field] = val

    if not updates:
        return Response({"error": "No update fields provided."}, status=status.HTTP_400_BAD_REQUEST)

    payslips_col.update_one({"payslip_id": id}, {"$set": updates})
    updated_payslip = payslips_col.find_one({"payslip_id": id})
    return Response(serialize_doc(updated_payslip), status=status.HTTP_200_OK)


@api_view(['DELETE'])
def delete_payslip(request, id):
    """
    DELETE /payslips/delete/<id>/
    """
    result = payslips_col.delete_one({"payslip_id": id})
    if result.deleted_count == 0:
        return Response({"error": "Payslip not found."}, status=status.HTTP_404_NOT_FOUND)
    
    return Response({"message": f"Payslip with ID {id} has been deleted successfully."}, status=status.HTTP_200_OK)


# =====================================================================
# FRONTEND STATIC SERVING
# =====================================================================

def serve_frontend(request, filename="index.html"):
    """
    Serves the static HTML/CSS/JS frontend files from Django.
    """
    backend_dir = os.path.dirname(os.path.abspath(__file__))
    project_dir = os.path.dirname(backend_dir)
    frontend_dir = os.path.join(project_dir, 'Frontend')
    
    # Prevent directory traversal
    filename = os.path.basename(filename)
    file_path = os.path.join(frontend_dir, filename)
    
    if not os.path.exists(file_path) or not os.path.isfile(file_path):
        file_path = os.path.join(frontend_dir, 'index.html')
        
    content_type = "text/html"
    if filename.endswith(".css"):
        content_type = "text/css"
    elif filename.endswith(".js"):
        content_type = "application/javascript"
    elif filename.endswith(".svg"):
        content_type = "image/svg+xml"
    elif filename.endswith(".png"):
        content_type = "image/png"
    elif filename.endswith(".jpg") or filename.endswith(".jpeg"):
        content_type = "image/jpeg"
    elif filename.endswith(".ico"):
        content_type = "image/x-icon"
        
    try:
        with open(file_path, "rb") as f:
            return HttpResponse(f.read(), content_type=content_type)
    except Exception as e:
        return HttpResponse(f"Error loading file: {str(e)}", status=500)
