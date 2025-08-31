import os
from datetime import date, time, timedelta

from app import app, db, Doctor, Patient, Appointment


def seed():
	"""Seed the database with initial data"""
	with app.app_context():
		try:
			# Check if we already have data
			existing_doctors = Doctor.query.count()
			existing_patients = Patient.query.count()
			
			if existing_doctors > 0 and existing_patients > 0:
				print(f"Database already has data: {existing_doctors} doctors, {existing_patients} patients")
				return
			
			print("Starting to seed database...")
			
			# Create doctors
			doctor1 = Doctor(id=1, name="Dr. Prateek K", department="Cardiology")
			doctor2 = Doctor(id=2, name="Dr. Prashanth M", department="Pediatrics")
			
			db.session.add(doctor1)
			db.session.add(doctor2)
			
			# Create patients
			patient1 = Patient(id=1, name="Rohil U", phone="7035764875")
			patient2 = Patient(id=2, name="Roshan P", phone="6738492085")
			
			db.session.add(patient1)
			db.session.add(patient2)
			
			db.session.commit()
			print("Doctors and patients created successfully")
			print("Seed complete: 2 doctors and 2 patients created")
			
		except Exception as e:
			print(f"Error during seeding: {e}")
			db.session.rollback()
			raise


if __name__ == "__main__":
	try:
		seed()
		print("Seeding completed successfully")
	except Exception as e:
		print(f"Seeding failed: {e}")
		exit(1)
