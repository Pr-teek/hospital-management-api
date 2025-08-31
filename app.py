import os
import sqlite3
from datetime import datetime, time
from pathlib import Path

from flask import Flask, jsonify, request, render_template, redirect, url_for
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import and_, UniqueConstraint
import requests

app = Flask(__name__)

# Database configuration
DB_PATH = "/app/data/hospital.db"
DB_URL = f"sqlite:///{DB_PATH}"

app.config["SQLALCHEMY_DATABASE_URI"] = DB_URL
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev")

db = SQLAlchemy(app)

def ensure_database_exists():
	"""Ensure database directory and file exist"""
	try:
		# Create data directory if it doesn't exist
		data_dir = Path("/app/data")
		data_dir.mkdir(parents=True, exist_ok=True)
		
		# Create empty database file if it doesn't exist
		if not Path(DB_PATH).exists():
			# Create empty SQLite database
			conn = sqlite3.connect(DB_PATH)
			conn.close()
			print(f"Created empty database at {DB_PATH}")
		
		return True
	except Exception as e:
		print(f"Error ensuring database exists: {e}")
		return False

def init_database():
	"""Initialize database tables"""
	try:
		if not ensure_database_exists():
			return False
		
		with app.app_context():
			db.create_all()
			print("Database tables created successfully")
			return True
	except Exception as e:
		print(f"Error creating database tables: {e}")
		return False

def safe_database_operation(operation_func, *args, **kwargs):
	"""Safely execute database operations with proper initialization"""
	try:
		# Ensure database exists and is initialized
		if not Path(DB_PATH).exists():
			if not init_database():
				return None
		else:
			# Try to use existing database
			try:
				return operation_func(*args, **kwargs)
			except Exception:
				# If failed, reinitialize
				if not init_database():
					return None
				return operation_func(*args, **kwargs)
		
		return operation_func(*args, **kwargs)
	except Exception as e:
		print(f"Database operation failed: {e}")
		return None

class Doctor(db.Model):
	id = db.Column(db.Integer, primary_key=True)
	name = db.Column(db.String(120), nullable=False)
	department = db.Column(db.String(120), nullable=False)

	def to_dict(self):
		return {"id": self.id, "name": self.name, "department": self.department}

class Patient(db.Model):
	id = db.Column(db.Integer, primary_key=True)
	name = db.Column(db.String(120), nullable=False)
	phone = db.Column(db.String(30), nullable=False)

	def to_dict(self):
		return {"id": self.id, "name": self.name, "phone": self.phone}

class Appointment(db.Model):
	id = db.Column(db.Integer, primary_key=True)
	doctor_id = db.Column(db.Integer, db.ForeignKey("doctor.id"), nullable=False)
	date = db.Column(db.Date, nullable=False)
	time = db.Column(db.Time, nullable=False)
	patient_id = db.Column(db.Integer, db.ForeignKey("patient.id"), nullable=False)

	doctor = db.relationship("Doctor")
	patient = db.relationship("Patient")

	__table_args__ = (
		UniqueConstraint("doctor_id", "date", "time", name="uq_doctor_datetime"),
	)

	def to_dict(self):
		return {
			"id": self.id,
			"doctor_id": self.doctor_id,
			"patient_id": self.patient_id,
			"date": self.date.isoformat(),
			"time": self.time.strftime("%H:%M"),
		}

CLINIC_START = time(9, 0)
CLINIC_END = time(17, 0)

def is_valid_slot(slot_time: time) -> bool:
	return slot_time.minute in (0, 30) and slot_time.second == 0 and slot_time.microsecond == 0

def within_clinic_hours(slot_time: time) -> bool:
	return CLINIC_START <= slot_time <= CLINIC_END

def is_holiday(date_str: str) -> bool:
	try:
		year = int(date_str.split("-")[0])
		resp = requests.get(f"https://date.nager.at/api/v3/PublicHolidays/{year}/US", timeout=5)
		if resp.status_code != 200:
			return False
		for item in resp.json():
			if item.get("date") == date_str:
				return True
		return False
	except Exception:
		return False

@app.route("/health", methods=["GET"]) 
def health():
	try:
		if ensure_database_exists():
			return jsonify({"status": "ok", "database": "accessible"}), 200
		else:
			return jsonify({"status": "error", "database": "not accessible"}), 500
	except Exception as e:
		return jsonify({"status": "error", "message": str(e)}), 500

@app.route("/doctors", methods=["GET"]) 
def get_doctors():
	doctors = safe_database_operation(lambda: Doctor.query.order_by(Doctor.id.asc()).all())
	if doctors is None:
		return jsonify([]), 500
	return jsonify([d.to_dict() for d in doctors])

@app.route("/patients", methods=["GET"]) 
def get_patients():
	patients = safe_database_operation(lambda: Patient.query.order_by(Patient.id.asc()).all())
	if patients is None:
		return jsonify([]), 500
	return jsonify([p.to_dict() for p in patients])

@app.route("/appointments", methods=["GET"]) 
def get_appointments():
	appointments = safe_database_operation(lambda: Appointment.query.order_by(Appointment.date.asc(), Appointment.time.asc()).all())
	if appointments is None:
		return jsonify([]), 500
	return jsonify([a.to_dict() for a in appointments])

@app.route("/ui/appointments")
def ui_appointments():
	doctor_id = request.args.get("doctor_id", type=int)
	date_str = request.args.get("date")
	
	appointments = safe_database_operation(lambda: Appointment.query.order_by(Appointment.date.asc(), Appointment.time.asc()).all())
	doctors = safe_database_operation(lambda: Doctor.query.order_by(Doctor.name.asc()).all())
	
	if appointments is None or doctors is None:
		return "Database not accessible. Please check the container logs.", 500
	
	query = appointments
	if doctor_id:
		query = [a for a in appointments if a.doctor_id == doctor_id]
	if date_str:
		try:
			filter_date = datetime.strptime(date_str, "%Y-%m-%d").date()
			query = [a for a in query if a.date == filter_date]
		except ValueError:
			pass
	
	return render_template("appointments.html", appointments=query, doctors=doctors)

@app.route("/ui/appointments/new", methods=["GET", "POST"]) 
def ui_new_appointment():
	doctors = safe_database_operation(lambda: Doctor.query.order_by(Doctor.name.asc()).all())
	patients = safe_database_operation(lambda: Patient.query.order_by(Patient.name.asc()).all())
	
	if doctors is None or patients is None:
		return "Database not accessible. Please check the container logs.", 500
	
	if request.method == "POST":
		doctor_id = request.form.get("doctor_id", type=int)
		patient_id = request.form.get("patient_id", type=int)
		date_str = request.form.get("date")
		time_str = request.form.get("time")

		try:
			appt_date = datetime.strptime(date_str, "%Y-%m-%d").date()
			appt_time = datetime.strptime(time_str, "%H:%M").time()
		except Exception:
			return render_template("new_appointment.html", doctors=doctors, patients=patients, error="Invalid date/time"), 400

		if is_holiday(date_str):
			return render_template("new_appointment.html", doctors=doctors, patients=patients, error="Clinic closed on public holidays"), 400
		if not is_valid_slot(appt_time) or not within_clinic_hours(appt_time):
			return render_template("new_appointment.html", doctors=doctors, patients=patients, error="Invalid time slot (09:00-17:00, every 30 min)"), 400

		try:
			conflict = safe_database_operation(lambda: Appointment.query.filter(
				and_(
					Appointment.doctor_id == doctor_id,
					Appointment.date == appt_date,
					Appointment.time == appt_time,
				)
			).first())
			
			if conflict:
				return render_template("new_appointment.html", doctors=doctors, patients=patients, error="Doctor already booked for this slot"), 409

			appt = Appointment(doctor_id=doctor_id, patient_id=patient_id, date=appt_date, time=appt_time)
			with app.app_context():
				db.session.add(appt)
				db.session.commit()
			return redirect(url_for("ui_appointments"))
		except Exception as e:
			return render_template("new_appointment.html", doctors=doctors, patients=patients, error=f"Database error: {str(e)}"), 500

	return render_template("new_appointment.html", doctors=doctors, patients=patients)

@app.route("/appointments", methods=["POST"]) 
def create_appointment():
	body = request.get_json(silent=True) or {}
	try:
		doctor_id = int(body.get("doctor_id"))
		patient_id = int(body.get("patient_id"))
		date_str = body.get("date")
		time_str = body.get("time")
	except (TypeError, ValueError):
		return jsonify({"error": "Invalid payload types"}), 400

	if not all([doctor_id, patient_id, date_str, time_str]):
		return jsonify({"error": "doctor_id, patient_id, date, time are required"}), 400

	doctor = safe_database_operation(lambda: db.session.get(Doctor, doctor_id))
	patient = safe_database_operation(lambda: db.session.get(Patient, patient_id))
	
	if not doctor:
		return jsonify({"error": "Doctor not found"}), 404
	if not patient:
		return jsonify({"error": "Patient not found"}), 404

	try:
		appt_date = datetime.strptime(date_str, "%Y-%m-%d").date()
		appt_time = datetime.strptime(time_str, "%H:%M").time()
	except ValueError:
		return jsonify({"error": "Invalid date or time format"}), 400

	if not is_valid_slot(appt_time):
		return jsonify({"error": "Time must be a 30-minute slot (HH:00 or HH:30)"}), 400
	if not within_clinic_hours(appt_time):
		return jsonify({"error": "Appointment outside clinic hours 09:00-17:00"}), 400

	conflict = safe_database_operation(lambda: Appointment.query.filter(
		and_(
			Appointment.doctor_id == doctor_id,
			Appointment.date == appt_date,
			Appointment.time == appt_time,
		)
	).first())
	
	if conflict:
		return jsonify({"error": "Doctor already booked for this date and time"}), 409

	appointment = Appointment(
		doctor_id=doctor_id,
		patient_id=patient_id,
		date=appt_date,
		time=appt_time,
	)
	
	try:
		with app.app_context():
			db.session.add(appointment)
			db.session.commit()
	except Exception as exc:
		return jsonify({"error": "Failed to create appointment", "details": str(exc)}), 500

	return jsonify(appointment.to_dict()), 201

@app.route("/appointments/<int:appointment_id>", methods=["DELETE"]) 
def delete_appointment(appointment_id: int):
	appointment = safe_database_operation(lambda: db.session.get(Appointment, appointment_id))
	if not appointment:
		return jsonify({"error": "Appointment not found"}), 404
	
	try:
		with app.app_context():
			db.session.delete(appointment)
			db.session.commit()
	except Exception as exc:
		return jsonify({"error": "Failed to delete appointment", "details": str(exc)}), 500
	
	return jsonify({"status": "deleted"}), 200

@app.cli.command("init-db")
def init_db_command():
	if init_database():
		print("Database initialized successfully")
	else:
		print("Failed to initialize database")

if __name__ == "__main__":
	if init_database():
		app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
	else:
		print("Failed to start application - database initialization failed")


