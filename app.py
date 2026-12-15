from __future__ import annotations

import csv
import base64
import hmac
import io
import json
import os
import re
import secrets
import click
import zipfile
from calendar import Calendar, monthrange
from datetime import date, datetime, time, timedelta
from functools import wraps
from html.parser import HTMLParser
from pathlib import Path
from typing import Optional
from urllib.parse import quote, urlsplit

from flask import Flask, Response, abort, flash, jsonify, redirect, render_template, request, send_file, session, url_for
from flask_login import LoginManager, UserMixin, current_user, login_required, login_user, logout_user
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.exc import IntegrityError
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash


BASE_DIR = Path(__file__).resolve().parent
db = SQLAlchemy()
login_manager = LoginManager()


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    name = db.Column(db.String(80), nullable=False)
    role = db.Column(db.String(40), nullable=False, default="管理員")
    active = db.Column(db.Boolean, default=True)

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)


class Institution(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False, default="i 照服示範機構")
    tax_id = db.Column(db.String(20), default="")
    phone = db.Column(db.String(40), default="")
    address = db.Column(db.String(255), default="")
    idle_minutes = db.Column(db.Integer, default=60)
    transfer_minutes = db.Column(db.Integer, default=30)


class Employee(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(40), unique=True, nullable=False)
    name = db.Column(db.String(80), nullable=False)
    gender = db.Column(db.String(10), default="")
    phone = db.Column(db.String(40), default="")
    role = db.Column(db.String(40), default="居服員")
    category = db.Column(db.String(40), default="居服")
    supervisor = db.Column(db.String(80), default="")
    hire_date = db.Column(db.Date, default=date.today)
    salary_type = db.Column(db.String(20), default="時薪制")
    hourly_rate = db.Column(db.Integer, default=200)
    monthly_salary = db.Column(db.Integer, default=0)
    status = db.Column(db.String(20), default="在職")
    address = db.Column(db.String(255), default="")
    notes = db.Column(db.Text, default="")


class EmployeeProfile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employee.id"), unique=True, nullable=False)
    id_no = db.Column(db.String(20), default="")
    birth_date = db.Column(db.Date, nullable=True)
    nationality = db.Column(db.String(40), default="本國")
    email = db.Column(db.String(120), default="")
    home_phone = db.Column(db.String(40), default="")
    line_id = db.Column(db.String(80), default="")
    city = db.Column(db.String(40), default="")
    district = db.Column(db.String(40), default="")
    deputy_supervisor = db.Column(db.String(80), default="")
    job_type = db.Column(db.String(20), default="全職")
    weekly_hours = db.Column(db.Integer, default=40)
    skills = db.Column(db.Text, default="")
    service_areas = db.Column(db.Text, default="")
    emergency_name = db.Column(db.String(80), default="")
    emergency_phone = db.Column(db.String(40), default="")
    emergency_relation = db.Column(db.String(40), default="")
    leave_date = db.Column(db.Date, nullable=True)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    employee = db.relationship("Employee", backref=db.backref("profile", uselist=False, cascade="all, delete-orphan"))


class Client(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    case_no = db.Column(db.String(40), unique=True, nullable=False)
    name = db.Column(db.String(80), nullable=False)
    gender = db.Column(db.String(10), default="")
    id_no = db.Column(db.String(20), default="")
    phone = db.Column(db.String(40), default="")
    cms_level = db.Column(db.String(20), default="")
    disability = db.Column(db.String(80), default="")
    main_supervisor = db.Column(db.String(80), default="")
    deputy_supervisor = db.Column(db.String(80), default="")
    service_start = db.Column(db.Date, default=date.today)
    status = db.Column(db.String(20), default="服務中")
    address = db.Column(db.String(255), default="")
    notes = db.Column(db.Text, default="")


class ClientProfile(db.Model):
    """Luna 個案基本資料的延伸欄位，獨立保存以相容既有資料庫。"""
    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), unique=True, nullable=False)
    welfare_type = db.Column(db.String(20), default="")
    ministry_case_no = db.Column(db.String(40), default="")
    birth_date = db.Column(db.Date, nullable=True)
    height = db.Column(db.Integer, default=0)
    weight = db.Column(db.Integer, default=0)
    calf_size = db.Column(db.Integer, default=0)
    category = db.Column(db.String(80), default="")
    source = db.Column(db.String(80), default="")
    language = db.Column(db.String(160), default="")
    city = db.Column(db.String(40), default="")
    district = db.Column(db.String(40), default="")
    village = db.Column(db.String(80), default="")
    contact_name = db.Column(db.String(80), default="")
    contact_relation = db.Column(db.String(40), default="")
    contact_phone = db.Column(db.String(40), default="")
    caregiver_name = db.Column(db.String(80), default="")
    caregiver_relation = db.Column(db.String(40), default="")
    caregiver_phone = db.Column(db.String(40), default="")
    living_status = db.Column(db.String(80), default="")
    education = db.Column(db.String(80), default="")
    disease_history = db.Column(db.Text, default="")
    care_summary = db.Column(db.Text, default="")
    service_end = db.Column(db.Date, nullable=True)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    client = db.relationship("Client", backref=db.backref("profile", uselist=False, cascade="all, delete-orphan"))


# 仁寶個案明細中沒有對應欄位的延伸資料，以 JSON 存在既有設定表，避免破壞既有 SQLite 結構。
CLIENT_EXTRA_FIELDS = [
    ("indigenous_status", "原住民身分"), ("indigenous_group", "原住民族別"),
    ("registered_postal", "戶籍地郵遞區號"), ("registered_address", "戶籍地址"),
    ("service_postal", "居住地郵遞區號"), ("service_road", "路街段"), ("service_others", "巷弄號樓室"),
    ("agent_name", "代理人姓名"), ("agent_id_no", "代理人身分證字號"), ("agent_phone", "代理人手機號碼"),
    ("agent_email", "代理人電子信箱"), ("agent_phone_home", "代理人電話(H)"), ("agent_phone_work", "代理人電話(O)"),
    ("disability_system", "身障類別制度"), ("disability_level", "障礙等級"),
    ("disability_categories", "身障類別"), ("disability_item", "身障項目別"),
    ("advanced_training", "進階訓練需求"), ("co_residents", "同住人員"),
    ("application_services", "申請服務種類"), ("family_map_note", "家系圖／生態圖備註"),
]

# 仁寶員工資料中目前既有 EmployeeProfile 沒有的欄位，以設定表保存，
# 讓舊有 SQLite 資料庫不需要破壞性重建即可逐步補齊。
EMPLOYEE_EXTRA_FIELDS = [
    ("religion", "宗教信仰"), ("education", "教育程度"),
    ("disability_status", "身心障礙者"), ("indigenous_status", "原住民"),
]


class ExternalRecord(db.Model):
    """Preserves the complete source payload for records synchronized from Luna."""
    id = db.Column(db.Integer, primary_key=True)
    entity_type = db.Column(db.String(20), nullable=False)
    entity_id = db.Column(db.Integer, nullable=False)
    source_system = db.Column(db.String(40), nullable=False, default="Luna")
    source_id = db.Column(db.String(80), nullable=False)
    payload = db.Column(db.Text, nullable=False, default="{}")
    synced_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    __table_args__ = (db.UniqueConstraint("entity_type", "source_system", "source_id", name="uq_external_record_source"),)


class EntityDocument(db.Model):
    """Editable history items for the client/employee sub-pages mirrored from Luna."""
    id = db.Column(db.Integer, primary_key=True)
    entity_type = db.Column(db.String(20), nullable=False)
    entity_id = db.Column(db.Integer, nullable=False)
    kind = db.Column(db.String(60), nullable=False)
    title = db.Column(db.String(160), nullable=False)
    recorded_on = db.Column(db.Date, nullable=False, default=date.today)
    status = db.Column(db.String(30), nullable=False, default="草稿")
    content = db.Column(db.Text, default="")
    attachment_name = db.Column(db.String(255), default="")
    attachment_type = db.Column(db.String(120), default="")
    attachment_data = db.Column(db.LargeBinary, nullable=True)
    created_by = db.Column(db.String(80), default="")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class CarePlan(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False)
    effective_from = db.Column(db.Date, nullable=False)
    effective_to = db.Column(db.Date, nullable=True)
    cms_level = db.Column(db.String(20), default="")
    approved_amount = db.Column(db.Integer, default=0)
    content = db.Column(db.Text, default="")
    client = db.relationship("Client", backref="care_plans")


class ClientStatusHistory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False)
    status = db.Column(db.String(20), nullable=False)
    start_date = db.Column(db.Date, nullable=False, default=date.today)
    end_date = db.Column(db.Date, nullable=True)
    reason = db.Column(db.String(160), default="")
    notes = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    client = db.relationship("Client", backref=db.backref("status_history", cascade="all, delete-orphan"))


class ServiceItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(40), unique=True, nullable=False)
    name = db.Column(db.String(120), nullable=False)
    item_type = db.Column(db.String(20), default="補助")
    unit_minutes = db.Column(db.Integer, default=30)
    price = db.Column(db.Integer, default=0)
    active = db.Column(db.Boolean, default=True)


class ServiceItemProfile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    service_item_id = db.Column(db.Integer, db.ForeignKey("service_item.id"), unique=True, nullable=False)
    description = db.Column(db.Text, default="")
    service_category = db.Column(db.String(40), default="居家服務")
    source = db.Column(db.String(40), default="Luna")
    service_item = db.relationship("ServiceItem", backref=db.backref("profile", uselist=False, cascade="all, delete-orphan"))


class ACodeUpdate(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    client_category = db.Column(db.String(40), default="居服")
    year_month = db.Column(db.String(7), nullable=False)
    code_type = db.Column(db.String(40), default="全部")
    file_name = db.Column(db.String(255), default="")
    error_message = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class PersonalizedServiceTime(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False)
    service_item_id = db.Column(db.Integer, db.ForeignKey("service_item.id"), nullable=False)
    minutes = db.Column(db.Integer, nullable=False, default=30)
    bind_service_time = db.Column(db.Boolean, default=False)
    notes = db.Column(db.String(255), default="")
    client = db.relationship("Client", backref=db.backref("personalized_service_times", cascade="all, delete-orphan"))
    service_item = db.relationship("ServiceItem")
    __table_args__ = (db.UniqueConstraint("client_id", "service_item_id", name="uq_client_service_time"),)


class Schedule(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False)
    employee_id = db.Column(db.Integer, db.ForeignKey("employee.id"), nullable=False)
    service_item_id = db.Column(db.Integer, db.ForeignKey("service_item.id"), nullable=False)
    service_date = db.Column(db.Date, nullable=False)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    quantity = db.Column(db.Integer, default=1)
    overtime_type = db.Column(db.String(20), default="平日")
    status = db.Column(db.String(30), default="尚未執行")
    notes = db.Column(db.Text, default="")
    client = db.relationship("Client", backref="schedules")
    employee = db.relationship("Employee", backref="schedules")
    service_item = db.relationship("ServiceItem")
    __table_args__ = (
        db.Index("ix_schedule_client_date", "client_id", "service_date"),
        db.Index("ix_schedule_employee_date", "employee_id", "service_date"),
        db.Index("ix_schedule_date_status", "service_date", "status"),
    )


class ScheduleSeries(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=True)
    recurrence_type = db.Column(db.String(20), nullable=False, default="weekly")
    weekday = db.Column(db.Integer, nullable=True)
    weekdays = db.Column(db.String(20), nullable=False, default="")
    interval_weeks = db.Column(db.Integer, nullable=False, default=1)
    occurrence_count = db.Column(db.Integer, nullable=False, default=1)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    occurrences = db.relationship("ScheduleOccurrence", back_populates="series", cascade="all, delete-orphan")


class ScheduleOccurrence(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    schedule_id = db.Column(db.Integer, db.ForeignKey("schedule.id", ondelete="CASCADE"), nullable=False, unique=True)
    series_id = db.Column(db.Integer, db.ForeignKey("schedule_series.id", ondelete="CASCADE"), nullable=False)
    sequence = db.Column(db.Integer, nullable=False)
    schedule = db.relationship("Schedule", backref=db.backref("occurrence", uselist=False, cascade="all, delete-orphan"))
    series = db.relationship("ScheduleSeries", back_populates="occurrences")
    __table_args__ = (
        db.UniqueConstraint("series_id", "sequence", name="uq_schedule_occurrence_sequence"),
        db.Index("ix_schedule_occurrence_series", "series_id"),
    )


class ScheduleServiceItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    schedule_id = db.Column(db.Integer, db.ForeignKey("schedule.id", ondelete="CASCADE"), nullable=False)
    service_item_id = db.Column(db.Integer, db.ForeignKey("service_item.id"), nullable=False)
    quantity = db.Column(db.Integer, nullable=False, default=1)
    minutes = db.Column(db.Integer, nullable=False, default=30)
    start_time = db.Column(db.Time, nullable=True)
    end_time = db.Column(db.Time, nullable=True)
    item_type = db.Column(db.String(20), nullable=False, default="補助")
    sequence = db.Column(db.Integer, nullable=False, default=0)
    merge_surcharge = db.Column(db.Boolean, nullable=False, default=False)
    schedule = db.relationship("Schedule", backref=db.backref("service_items", cascade="all, delete-orphan", order_by="ScheduleServiceItem.sequence"))
    service_item = db.relationship("ServiceItem")
    __table_args__ = (
        db.UniqueConstraint("schedule_id", "sequence", name="uq_schedule_service_item_sequence"),
        db.Index("ix_schedule_service_item_schedule", "schedule_id"),
        db.Index("ix_schedule_service_item_item", "service_item_id"),
    )


class ScheduleStatusHistory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    schedule_id = db.Column(db.Integer, db.ForeignKey("schedule.id", ondelete="CASCADE"), nullable=False)
    from_status = db.Column(db.String(30), nullable=False, default="")
    to_status = db.Column(db.String(30), nullable=False)
    changed_by = db.Column(db.String(80), nullable=False, default="system")
    changed_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    schedule = db.relationship("Schedule", backref=db.backref("status_history", cascade="all, delete-orphan", order_by="ScheduleStatusHistory.changed_at"))
    __table_args__ = (db.Index("ix_schedule_status_history_schedule", "schedule_id", "changed_at"),)


class ServiceRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    schedule_id = db.Column(db.Integer, db.ForeignKey("schedule.id"), nullable=True)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False)
    employee_id = db.Column(db.Integer, db.ForeignKey("employee.id"), nullable=False)
    service_item_id = db.Column(db.Integer, db.ForeignKey("service_item.id"), nullable=False)
    service_date = db.Column(db.Date, nullable=False)
    checkin_time = db.Column(db.Time, nullable=False)
    checkout_time = db.Column(db.Time, nullable=False)
    quantity = db.Column(db.Integer, default=1)
    minutes = db.Column(db.Integer, default=60)
    status = db.Column(db.String(30), default="已簽退")
    notes = db.Column(db.Text, default="")
    client = db.relationship("Client")
    employee = db.relationship("Employee")
    service_item = db.relationship("ServiceItem")
    schedule = db.relationship("Schedule")
    __table_args__ = (
        db.Index("ix_service_record_client_date", "client_id", "service_date"),
        db.Index("ix_service_record_employee_date", "employee_id", "service_date"),
        db.Index("ix_service_record_schedule", "schedule_id"),
    )


class LeaveRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employee.id"), nullable=False)
    leave_type = db.Column(db.String(40), default="事假")
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(30), default="已核准")
    notes = db.Column(db.Text, default="")
    employee = db.relationship("Employee")


class LeaveTiming(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    leave_id = db.Column(db.Integer, db.ForeignKey("leave_record.id"), unique=True, nullable=False)
    start_time = db.Column(db.Time, nullable=True)
    end_time = db.Column(db.Time, nullable=True)
    revoked_at = db.Column(db.DateTime, nullable=True)
    leave = db.relationship("LeaveRecord", backref=db.backref("timing", uselist=False, cascade="all, delete-orphan"))


class Certificate(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employee.id"), nullable=False)
    cert_type = db.Column(db.String(120), nullable=False)
    cert_no = db.Column(db.String(80), default="")
    issued_on = db.Column(db.Date, nullable=True)
    expires_on = db.Column(db.Date, nullable=True)
    notes = db.Column(db.Text, default="")
    employee = db.relationship("Employee")


class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(160), nullable=False)
    body = db.Column(db.Text, nullable=False)
    message_type = db.Column(db.String(30), default="員工訊息")
    recipient = db.Column(db.String(120), default="全部")
    created_by = db.Column(db.String(80), default="system")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class PayrollSetting(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    setting_type = db.Column(db.String(30), default="加給")
    amount = db.Column(db.Integer, default=0)
    active = db.Column(db.Boolean, default=True)


class AuditLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    module = db.Column(db.String(80), nullable=False)
    action = db.Column(db.String(80), nullable=False)
    target = db.Column(db.String(160), default="")
    actor = db.Column(db.String(80), default="system")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class CalendarEvent(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(160), nullable=False)
    event_date = db.Column(db.Date, nullable=False)
    event_type = db.Column(db.String(40), default="機構行事曆")
    owner = db.Column(db.String(80), default="全部")
    notes = db.Column(db.Text, default="")


class VisitRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False)
    employee_id = db.Column(db.Integer, db.ForeignKey("employee.id"), nullable=True)
    filled_on = db.Column(db.Date, nullable=False, default=date.today)
    next_review_on = db.Column(db.Date, nullable=True)
    visit_on = db.Column(db.Date, nullable=False, default=date.today)
    visit_type = db.Column(db.String(40), default="家訪")
    location = db.Column(db.String(80), default="案家")
    subject = db.Column(db.String(120), default="個案及家屬")
    content = db.Column(db.Text, default="")
    follow_up = db.Column(db.Text, default="")
    reviewer = db.Column(db.String(80), default="")
    reviewed = db.Column(db.Boolean, default=False)
    client = db.relationship("Client")
    employee = db.relationship("Employee")


class FormRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False)
    form_type = db.Column(db.String(120), nullable=False)
    filled_on = db.Column(db.Date, nullable=False, default=date.today)
    next_review_on = db.Column(db.Date, nullable=True)
    filled_by = db.Column(db.String(80), default="")
    status = db.Column(db.String(30), default="已完成")
    content = db.Column(db.Text, default="")
    client = db.relationship("Client")


class Contract(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False)
    contract_no = db.Column(db.String(60), unique=True, nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=True)
    status = db.Column(db.String(30), default="有效")
    notes = db.Column(db.Text, default="")
    client = db.relationship("Client")


class Attendance(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employee.id"), nullable=False)
    work_date = db.Column(db.Date, nullable=False)
    clock_in = db.Column(db.Time, nullable=True)
    clock_out = db.Column(db.Time, nullable=True)
    overtime_start = db.Column(db.Time, nullable=True)
    overtime_end = db.Column(db.Time, nullable=True)
    has_leave = db.Column(db.Boolean, default=False)
    notes = db.Column(db.Text, default="")
    employee = db.relationship("Employee")


class EmployeeShiftAssignment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employee.id"), nullable=False)
    year_month = db.Column(db.String(7), nullable=False)
    shift_name = db.Column(db.String(40), default="早班")
    employee = db.relationship("Employee")
    __table_args__ = (db.UniqueConstraint("employee_id", "year_month", name="uq_employee_shift_month"),)


class Interviewee(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), nullable=False)
    gender = db.Column(db.String(10), default="")
    phone = db.Column(db.String(40), default="")
    city = db.Column(db.String(40), default="")
    district = db.Column(db.String(40), default="")
    interview_date = db.Column(db.Date, nullable=False, default=date.today)
    status = db.Column(db.String(30), default="待面試")
    notes = db.Column(db.Text, default="")


class InterviewProfile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    interviewee_id = db.Column(db.Integer, db.ForeignKey("interviewee.id"), unique=True, nullable=False)
    nationality = db.Column(db.String(20), default="本國")
    id_no = db.Column(db.String(20), default="")
    birth_date = db.Column(db.Date, nullable=True)
    address = db.Column(db.String(255), default="")
    residence = db.Column(db.String(255), default="")
    religion = db.Column(db.String(40), default="")
    education = db.Column(db.String(40), default="")
    disability = db.Column(db.String(40), default="")
    indigenous = db.Column(db.String(10), default="否")
    languages = db.Column(db.String(160), default="")
    interview_content = db.Column(db.Text, default="")
    interviewee = db.relationship("Interviewee", backref=db.backref("profile", uselist=False, cascade="all, delete-orphan"))


class HealthRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employee.id"), nullable=True)
    record_type = db.Column(db.String(40), nullable=False)
    recorded_on = db.Column(db.Date, nullable=False, default=date.today)
    brand = db.Column(db.String(80), default="")
    value = db.Column(db.String(120), default="")
    status = db.Column(db.String(30), default="")
    notes = db.Column(db.Text, default="")
    client = db.relationship("Client")
    employee = db.relationship("Employee")


class HolidaySetting(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    holiday_date = db.Column(db.Date, unique=True, nullable=False)
    name = db.Column(db.String(80), nullable=False)
    holiday_type = db.Column(db.String(30), default="國定假日")


class CloseAccountSetting(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    year_month = db.Column(db.String(7), unique=True, nullable=False)
    closed = db.Column(db.Boolean, default=True)
    closed_by = db.Column(db.String(80), default="")
    closed_at = db.Column(db.DateTime, default=datetime.utcnow)


class AppSetting(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    section = db.Column(db.String(60), nullable=False)
    key = db.Column(db.String(100), nullable=False)
    value = db.Column(db.Text, default="")
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    __table_args__ = (db.UniqueConstraint("section", "key", name="uq_app_setting"),)


class SatisfactionFeedback(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employee.id"), nullable=True)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=True)
    recorded_on = db.Column(db.Date, default=date.today, nullable=False)
    score = db.Column(db.Integer, default=5)
    category = db.Column(db.String(80), default="服務品質")
    content = db.Column(db.Text, default="")
    employee = db.relationship("Employee")
    client = db.relationship("Client")


class ReportJob(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    report_type = db.Column(db.String(80), nullable=False)
    year_month = db.Column(db.String(7), nullable=False)
    filters = db.Column(db.Text, default="{}")
    created_by = db.Column(db.String(80), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    status = db.Column(db.String(30), default="產生完畢")


class RenbaoSyncLog(db.Model):
    """Records each user-triggered Renbao/Luna import attempt."""
    id = db.Column(db.Integer, primary_key=True)
    source_system = db.Column(db.String(40), nullable=False, default="Luna")
    status = db.Column(db.String(20), nullable=False, default="完成")
    started_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    finished_at = db.Column(db.DateTime, nullable=True)
    created_count = db.Column(db.Integer, nullable=False, default=0)
    updated_count = db.Column(db.Integer, nullable=False, default=0)
    skipped_count = db.Column(db.Integer, nullable=False, default=0)
    error_count = db.Column(db.Integer, nullable=False, default=0)
    details = db.Column(db.Text, nullable=False, default="[]")


@login_manager.user_loader
def load_user(user_id: str) -> Optional[User]:
    return db.session.get(User, int(user_id))


def create_app(config: Optional[dict] = None) -> Flask:
    app = Flask(__name__)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)
    app.config["SECRET_KEY"] = os.environ.get("CARE_SECRET_KEY") or secrets.token_hex(32)
    database_path = Path(os.environ.get("CARE_DATABASE_PATH", str(BASE_DIR / "care.db"))).resolve()
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{database_path.as_posix()}"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_SECURE"] = os.environ.get("CARE_SECURE_COOKIES", "0") == "1"
    app.config["CSRF_ENABLED"] = True
    if config:
        app.config.update(config)
        if app.config.get("TESTING") and "CSRF_ENABLED" not in config:
            app.config["CSRF_ENABLED"] = False

    db.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "login"
    login_manager.login_message = "請先登入系統。"

    @app.before_request
    def protect_request():
        if current_user.is_authenticated:
            now = datetime.utcnow()
            last_activity = session.get("last_activity")
            institution = Institution.query.first()
            idle_minutes = max(1, institution.idle_minutes if institution else 60)
            if last_activity:
                try:
                    if now - datetime.fromisoformat(last_activity) > timedelta(minutes=idle_minutes):
                        logout_user()
                        session.clear()
                        flash("登入已逾時，請重新登入。", "error")
                        return redirect(url_for("login"))
                except ValueError:
                    session.pop("last_activity", None)
            session["last_activity"] = now.isoformat()

            feature = endpoint_feature(request.endpoint or "")
            if feature and not role_can(current_user.role, feature):
                flash("您的角色沒有此功能權限。", "error")
                return redirect(url_for("dashboard"))

        if request.method == "POST" and app.config.get("CSRF_ENABLED", True):
            expected = session.get("_csrf_token", "")
            supplied = request.form.get("csrf_token", "") or request.headers.get("X-CSRF-Token", "")
            if not expected or not supplied or not hmac.compare_digest(expected, supplied):
                abort(400, description="CSRF token validation failed")

    @app.context_processor
    def shared_template_context():
        token = session.get("_csrf_token")
        if not token:
            token = secrets.token_urlsafe(32)
            session["_csrf_token"] = token
        institution = Institution.query.first() if current_user.is_authenticated else None
        unread_count = 0
        if current_user.is_authenticated:
            read_ids = {
                safe_int(value) for value in setting_value("messages", f"read:{current_user.id}", "").split(",")
                if safe_int(value)
            }
            message_query = Message.query.filter(Message.recipient.in_(["全部", current_user.name]))
            unread_count = message_query.filter(~Message.id.in_(read_ids)).count() if read_ids else message_query.count()
        return {
            "csrf_token": token,
            "institution": institution,
            "unread_count": unread_count,
            "extension_chrome_url": os.environ.get("CARE_EXTENSION_CHROME_URL", "").strip(),
            "extension_edge_url": os.environ.get("CARE_EXTENSION_EDGE_URL", "").strip(),
            "active_menu": active_menu_name(request.endpoint or "", request.view_args or {}),
            "gender_label": gender_label,
        }

    @app.after_request
    def encode_download_name(response):
        # HTTP headers must be Latin-1 encodable under Gunicorn.
        value = response.headers.get("Content-Disposition", "")
        if value and not value.isascii():
            match = re.fullmatch(r'attachment; filename="([^"]+)"', value)
            if match:
                name = match.group(1)
                suffix = Path(name).suffix
                fallback = "download" + (suffix if suffix.isascii() else "")
                response.headers.set("Content-Disposition", "attachment", filename=fallback)
                response.headers["Content-Disposition"] += "; filename*=UTF-8''" + quote(name, safe="")
        return response

    @app.errorhandler(ValueError)
    def invalid_value(error):
        db.session.rollback()
        message = str(error) or "輸入格式不正確。"
        if request.accept_mimetypes.best == "application/json":
            return jsonify({"error": message}), 400
        flash(message, "error")
        return redirect(request.referrer or url_for("dashboard"))

    @app.errorhandler(IntegrityError)
    def integrity_error(_error):
        db.session.rollback()
        message = "資料重複或仍被其他資料使用，請檢查後再試。"
        if request.accept_mimetypes.best == "application/json":
            return jsonify({"error": message}), 409
        flash(message, "error")
        return redirect(request.referrer or url_for("dashboard"))

    register_routes(app)
    return app


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if current_user.role != "管理員":
            flash("此功能限管理員使用。", "error")
            return redirect(url_for("dashboard"))
        return view(*args, **kwargs)
    return wrapped


def endpoint_feature(endpoint: str) -> str:
    groups = {
        "clients": ("client", "clients"),
        "employees": ("employee", "employees", "health"),
        "schedules": ("schedule", "schedules", "records", "attendance", "calendar", "visit", "form_", "contracts", "interviews", "messages", "service_items", "location", "evaluations"),
        "reports": ("payroll", "reports", "report_", "analytics"),
        "settings": ("settings", "parameters", "parameter_", "audit_logs"),
    }
    for feature, prefixes in groups.items():
        if endpoint.startswith(prefixes):
            return feature
    return ""


def role_can(role: str, feature: str) -> bool:
    if role == "管理員":
        return True
    value = setting_value("roles", f"{role}:{feature}", "")
    if not value and feature == "reports":
        value = setting_value("roles", f"{role}:payroll", "")
    return value.lower() != "off"


def active_menu_name(endpoint: str, view_args: dict) -> str:
    if endpoint == "calendar_events":
        return "personal-calendar" if view_args.get("section") == "personal" else "institution-calendar"
    groups = {
        "clients": ("client", "clients"), "dashboard": ("dashboard",),
        "schedules": ("schedule", "schedules", "records"), "location": ("location",),
        "visits": ("visit",), "health": ("health",), "reminders": ("form_reminders",),
        "forms": ("form_overview", "form_copy", "forms_csv"), "contracts": ("contracts",),
        "settings": ("settings", "audit_logs"), "employees": ("employee", "employees"),
        "attendance": ("attendance",), "interviews": ("interviews", "interview_"),
        "messages": ("messages", "message_"), "service-items": ("service_items",),
        "payroll": ("payroll",), "reports": ("reports", "report_"),
        "evaluations": ("evaluations",), "parameters": ("parameters", "parameter_"),
    }
    if endpoint == "analytics":
        return f"analytics-{view_args.get('view', '')}"
    for name, prefixes in groups.items():
        if endpoint.startswith(prefixes):
            return name
    return ""


def parse_date(value: Optional[str], fallback: Optional[date] = None) -> Optional[date]:
    if not value:
        return fallback
    return datetime.strptime(value, "%Y-%m-%d").date()


def gender_label(value: object) -> str:
    """將仁寶資料中的 0/1 性別代碼轉成使用者看得懂的文字。"""
    return {"0": "女性", "1": "男性", "女": "女性", "男": "男性", "女性": "女性", "男性": "男性"}.get(str(value or ""), str(value or "—"))


def parse_time(value: Optional[str], fallback: Optional[time] = None) -> Optional[time]:
    if not value:
        return fallback
    return datetime.strptime(value, "%H:%M").time()


def safe_int(value: Optional[str], fallback: int = 0) -> int:
    try:
        return int(value or fallback)
    except (TypeError, ValueError):
        return fallback


def decode_csv_upload(payload: bytes) -> str:
    """Decode CSV files exported by modern browsers or Traditional Chinese Excel."""
    for encoding in ("utf-8-sig", "cp950", "big5"):
        try:
            return payload.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("CSV 編碼無法辨識，請另存為 UTF-8 或 Big5 CSV 後再匯入。")


class LcmsHTMLTableParser(HTMLParser):
    """Collect visible table cells without executing scripts from an LCMS export."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[tuple[str, str]]] = []
        self.visible_text: list[str] = []
        self._skip_depth = 0
        self._row_stack: list[list[tuple[str, str]]] = []
        self._cell_stack: list[dict[str, object]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        tag = tag.lower()
        if tag in {"script", "style"}:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if tag == "tr":
            self._row_stack.append([])
        elif tag in {"th", "td"} and self._row_stack:
            self._cell_stack.append({"tag": tag, "parts": [], "row": self._row_stack[-1]})
        elif tag == "br" and self._cell_stack:
            self._cell_stack[-1]["parts"].append("\n")
        elif tag == "img" and self._cell_stack:
            source = dict(attrs).get("src", "") or ""
            if "checkbox_checked" in source:
                self._cell_stack[-1]["parts"].append("☑")
            elif "checkbox" in source:
                self._cell_stack[-1]["parts"].append("☐")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in {"script", "style"}:
            self._skip_depth = max(0, self._skip_depth - 1)
            return
        if self._skip_depth:
            return
        if tag in {"th", "td"} and self._cell_stack:
            cell = self._cell_stack.pop()
            value = normalize_html_text("".join(cell["parts"]))
            cell["row"].append((str(cell["tag"]), value))
        elif tag == "tr" and self._row_stack:
            row = self._row_stack.pop()
            if row:
                self.rows.append(row)

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        if data.strip():
            self.visible_text.append(data)
        if self._cell_stack:
            self._cell_stack[-1]["parts"].append(data)


def normalize_html_text(value: str) -> str:
    lines = [re.sub(r"[\t\f\v ]+", " ", line).strip() for line in value.replace("\r", "").split("\n")]
    return "\n".join(line for line in lines if line).strip()


def parse_roc_date(value: str) -> Optional[date]:
    match = re.search(r"(?<!\d)(\d{2,4})[/-](\d{1,2})[/-](\d{1,2})(?!\d)", value or "")
    if not match:
        return None
    year, month, day = map(int, match.groups())
    if year < 1911:
        year += 1911
    try:
        return date(year, month, day)
    except ValueError:
        return None


def parse_lcms_html(payload: bytes) -> dict[str, object]:
    if len(payload) > 10 * 1024 * 1024:
        raise ValueError("HTML 檔案不可超過 10 MB。")
    text = decode_csv_upload(payload)
    if "照顧服務管理資訊平臺" not in text or "個案姓名" not in text:
        raise ValueError("這不是可辨識的照顧服務管理資訊平臺 HTML 匯出檔。")
    parser = LcmsHTMLTableParser()
    parser.feed(text)
    fields: dict[str, str] = {}
    for row in parser.rows:
        for index, (kind, label) in enumerate(row):
            if kind != "th":
                continue
            value = next((cell_value for cell_kind, cell_value in row[index + 1:] if cell_kind == "td"), "")
            clean_label = re.sub(r"^[＊*\s]+", "", label).strip()
            if clean_label and value:
                fields.setdefault(clean_label, value)

    def field(*labels: str) -> str:
        for label in labels:
            for key, value in fields.items():
                if key == label or key.startswith(label + "\n") or key.startswith(label + "※"):
                    return value
        return ""

    visible = normalize_html_text("\n".join(parser.visible_text))
    identity_match = re.search(r"個案姓名/身分證字號\s*[：:]\s*([^/\n]+)\s*/\s*([A-Z][12]\d{8,9})", visible, re.I)
    source_match = re.search(r"(?:q?ca110id[=:]\s*[\"']?|ca110id=)(\d{6,})", text, re.I)
    name = field("個案姓名").split("\n", 1)[0].strip()
    id_no = field("個案身分證").split("\n", 1)[0].strip().upper()
    if identity_match:
        name = name or identity_match.group(1).strip()
        id_no = id_no or identity_match.group(2).strip().upper()
    if not name or not id_no:
        raise ValueError("HTML 中找不到完整的個案姓名與身分證字號，無法安全建立或更新個案。")

    cms_match = re.search(r"第\s*(\d+)\s*級", field("CMS等級"))
    amount_match = re.search(r"給付額度[：:]\s*([\d,]+)\s*元", field("照顧及專業服務"))
    service_pattern = re.compile(r"\b([A-Z]{1,3}\d{2}[a-z]?)\s*\[([^\]]+)\](?:\([^)]*\))?\s*[×*]?\s*([\d.]+)?\s*(組/月|元/年|組|次|元)?", re.I)
    services: list[dict[str, object]] = []
    seen_codes: set[str] = set()
    for match in service_pattern.finditer(visible):
        code = match.group(1).upper()
        if code in seen_codes:
            continue
        seen_codes.add(code)
        services.append({
            "code": code, "name": match.group(2).strip(),
            "quantity": float(match.group(3)) if match.group(3) else None,
            "unit": match.group(4) or "",
        })

    language_value = field("常用語言")
    checked_languages = re.findall(r"☑\s*([^☑☐，,\n]+)", language_value)
    address = field("居住(通訊)地址", "戶籍地址")
    city_match = re.match(r"(.{2,3}[市縣])(.{1,4}[區鄉鎮市])", address)
    contact_phone = field("聯絡人手機") or field("聯絡人電話(H)") or field("聯絡人電話(O)")
    caregiver_name = field("B1a.主要照顧者姓名")
    caregiver_relation = field("B1b.與個案之關係")
    plan_summary = field("計畫簡述")
    subject_summary = field("主旨、異動摘要")
    application_date = parse_roc_date(field("申請日"))
    plan_date = parse_roc_date(field("近一次照顧計畫送審日期")) or application_date or date.today()
    return {
        "source_id": source_match.group(1) if source_match else f"ID-{id_no}",
        "name": name, "id_no": id_no, "phone": field("個案電話"),
        "gender": {"男": "男性", "女": "女性"}.get(field("性別"), field("性別")),
        "birth_date": parse_roc_date(field("個案生日")),
        "address": address, "city": city_match.group(1) if city_match else "",
        "district": city_match.group(2) if city_match else "",
        "living_status": field("目前居住狀況"),
        "language": "、".join(checked_languages),
        "welfare_type": field("長照福利身份"),
        "contact_name": field("聯絡人姓名"), "contact_phone": contact_phone,
        "contact_relation": field("聯絡人與需要服務者關係或身分"),
        "caregiver_name": caregiver_name, "caregiver_relation": caregiver_relation,
        "indigenous_status": field("原住民身分"), "indigenous_group": field("原住民族別"),
        "registered_postal": field("戶籍地郵遞區號"), "registered_address": field("戶籍地址"),
        "service_postal": field("居住地郵遞區號"), "service_road": field("路街段"), "service_others": field("巷弄號樓室"),
        "agent_name": field("代理人姓名"), "agent_id_no": field("代理人身分證字號"), "agent_phone": field("代理人手機號碼"),
        "agent_email": field("代理人電子信箱"), "agent_phone_home": field("電話(H)"), "agent_phone_work": field("電話(O)"),
        "disability_system": field("身障類別制度"), "disability_level": field("障礙等級"),
        "disability_categories": field("身障類別"), "disability_item": field("身障項目別"),
        "advanced_training": field("進階訓練"), "co_residents": field("同住人員"),
        "application_services": field("申請服務種類"), "family_map_note": field("家系圖", "生態圖"),
        "cms_level": f"第{cms_match.group(1)}級" if cms_match else "",
        "application_date": application_date, "plan_date": plan_date,
        "approved_amount": int(amount_match.group(1).replace(",", "")) if amount_match else 0,
        "subject_summary": subject_summary, "plan_summary": plan_summary,
        "services": services,
    }


def safe_float(value: Optional[str]) -> Optional[float]:
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def require_date_order(start: Optional[date], end: Optional[date], label: str) -> None:
    if start and end and end < start:
        raise ValueError(f"{label}結束日不可早於開始日。")


def require_time_order(start: Optional[time], end: Optional[time], label: str) -> None:
    if start and end and end <= start:
        raise ValueError(f"{label}結束時間必須晚於開始時間。")


def require_coordinates(latitude: Optional[float], longitude: Optional[float]) -> None:
    if (latitude is None) != (longitude is None):
        raise ValueError("緯度與經度必須同時填寫。")
    if latitude is not None and not -90 <= latitude <= 90:
        raise ValueError("緯度必須介於 -90 到 90。")
    if longitude is not None and not -180 <= longitude <= 180:
        raise ValueError("經度必須介於 -180 到 180。")


NON_BLOCKING_SCHEDULE_STATUSES = {"案主請假", "居服員請假無代", "服務未遇"}
EDITABLE_SCHEDULE_STATUSES = {"尚未執行", "已簽到", "案主請假", "請假申請中", "居服員請假無代", "居服員請假有代", "服務未遇"}
RECURRENCE_TYPES = {"weekly", "biweekly", "monthly"}


def safe_schedule_return(value: Optional[str], fallback: str) -> str:
    if not value:
        return fallback
    target = urlsplit(value)
    if target.scheme or target.netloc or not target.path.startswith("/") or target.path.startswith("//"):
        return fallback
    parts = [part for part in target.path.split("/") if part]
    if parts == ["schedules"] or (len(parts) == 2 and parts[0] in {"clients", "employees"} and parts[1].isdigit()):
        return value
    return fallback


def recurrence_dates(
    start: date, end: date, recurrence_type: str, weekday: Optional[int] = None,
    weekdays: Optional[list[int]] = None,
) -> list[date]:
    if recurrence_type not in RECURRENCE_TYPES or end < start:
        return []
    dates: list[date] = []
    if recurrence_type == "monthly":
        index = 0
        while True:
            month_index = (start.month - 1) + index
            year = start.year + month_index // 12
            month = month_index % 12 + 1
            current = date(year, month, min(start.day, monthrange(year, month)[1]))
            if current > end:
                break
            if len(dates) >= 104:
                raise ValueError("週期排班最多建立 104 筆，請縮短日期區間。")
            dates.append(current)
            index += 1
        return dates

    selected = sorted({value for value in (weekdays if weekdays is not None else [weekday]) if value in range(7)})
    if not selected:
        return []
    anchor_week = start - timedelta(days=start.weekday())
    current = start
    interval = 2 if recurrence_type == "biweekly" else 1
    while current <= end:
        week_index = (current - anchor_week).days // 7
        if week_index % interval == 0 and current.weekday() in selected:
            if len(dates) >= 104:
                raise ValueError("週期排班最多建立 104 筆，請縮短日期區間。")
            dates.append(current)
        current += timedelta(days=1)
    return dates


def submitted_service_items(form) -> tuple[list[dict], list[str]]:
    ids = form.getlist("service_item_ids") or form.getlist("service_item_id")
    quantities = form.getlist("quantities") or form.getlist("quantity")
    minutes = form.getlist("minutes")
    start_times = form.getlist("item_start_times")
    end_times = form.getlist("item_end_times")
    item_types = form.getlist("item_types")
    surcharges = set(form.getlist("merge_surcharges"))
    rows, errors = [], []
    for sequence, raw_id in enumerate(ids):
        if not raw_id:
            continue
        quantity = safe_int(quantities[sequence] if sequence < len(quantities) else "1")
        raw_minutes = minutes[sequence] if sequence < len(minutes) else ""
        item_minutes = safe_int(raw_minutes) if raw_minutes else None
        if quantity <= 0 or (item_minutes is not None and item_minutes <= 0):
            errors.append("服務項目的數量與分鐘必須為正數。")
            continue
        try:
            item_start_time = parse_time(start_times[sequence]) if sequence < len(start_times) else None
            item_end_time = parse_time(end_times[sequence]) if sequence < len(end_times) else None
        except ValueError:
            errors.append("服務項目的起訖時間格式不正確。")
            continue
        rows.append({
            "service_item_id": safe_int(raw_id), "quantity": quantity, "minutes": item_minutes,
            "start_time": item_start_time, "end_time": item_end_time,
            "item_type": item_types[sequence] if sequence < len(item_types) else "",
            "sequence": sequence, "merge_surcharge": str(sequence) in surcharges,
        })
    if not rows:
        errors.append("至少需要一個有效的服務項目。")
    return rows, errors


def month_is_closed(service_date: date) -> bool:
    return CloseAccountSetting.query.filter_by(year_month=service_date.strftime("%Y-%m"), closed=True).first() is not None


def effective_service_minutes(client_id: int, item: ServiceItem) -> int:
    custom = PersonalizedServiceTime.query.filter_by(
        client_id=client_id, service_item_id=item.id, bind_service_time=True,
    ).first()
    return max(1, custom.minutes if custom else item.unit_minutes or 30)


def plan_service_item_times(start_time: time, service_rows: list[dict]) -> time:
    cursor = datetime.combine(date.today(), start_time)
    service_day = cursor.date()
    for row in service_rows:
        quantity = safe_int(row.get("quantity"))
        unit_minutes = safe_int(row.get("minutes"))
        if quantity <= 0 or unit_minutes <= 0:
            raise ValueError("服務項目的數量與分鐘必須為正數。")
        row["start_time"] = cursor.time()
        cursor += timedelta(minutes=quantity * unit_minutes)
        if cursor.date() != service_day:
            raise ValueError("服務項目計算後跨日，請調整開始時間、數量或分鐘。")
        row["end_time"] = cursor.time()
    return cursor.time()


def set_schedule_status(schedule: Schedule, status: str) -> None:
    if schedule.status == status:
        return
    old_status = schedule.status or ""
    schedule.status = status
    actor = current_user.name if getattr(current_user, "is_authenticated", False) else "system"
    db.session.add(ScheduleStatusHistory(schedule=schedule, from_status=old_status, to_status=status, changed_by=actor))


def complete_schedule(schedule: Schedule) -> bool:
    if schedule.status in NON_BLOCKING_SCHEDULE_STATUSES or ServiceRecord.query.filter_by(schedule_id=schedule.id).first():
        return False
    duration = int((datetime.combine(date.today(), schedule.end_time) - datetime.combine(date.today(), schedule.start_time)).total_seconds() / 60)
    set_schedule_status(schedule, "已簽退")
    service_items = schedule.service_items or [ScheduleServiceItem(
        service_item_id=schedule.service_item_id, quantity=schedule.quantity, minutes=duration,
    )]
    for item in service_items:
        item_start_time = item.start_time or schedule.start_time
        item_end_time = item.end_time or schedule.end_time
        db.session.add(ServiceRecord(
            schedule_id=schedule.id, client_id=schedule.client_id, employee_id=schedule.employee_id,
            service_item_id=item.service_item_id, service_date=schedule.service_date,
            checkin_time=item_start_time, checkout_time=item_end_time,
            quantity=item.quantity, minutes=item.minutes * item.quantity, status="已簽退",
        ))
    return True


def csv_response(filename: str, headers: list[str], rows: list[list[object]]) -> Response:
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(headers)
    writer.writerows(rows)
    return Response("\ufeff" + output.getvalue(), mimetype="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def xlsx_bytes_from_csv(payload: bytes) -> bytes:
    """Create a dependency-free, Excel-compatible workbook from exported CSV bytes.

    The production Luna export is a ZIP containing an XLSX workbook. Keeping the
    writer small avoids adding a heavy spreadsheet dependency to the NAS image,
    while preserving the exact exported columns and Traditional Chinese text.
    """
    import csv
    from xml.sax.saxutils import escape

    text = payload.decode("utf-8-sig", errors="replace")
    rows = list(csv.reader(io.StringIO(text)))
    def cell_ref(column: int, row: int) -> str:
        value = ""
        number = column
        while number:
            number, remainder = divmod(number - 1, 26)
            value = chr(65 + remainder) + value
        return f"{value}{row}"
    sheet_rows = []
    for row_number, values in enumerate(rows, 1):
        cells = []
        for column_number, value in enumerate(values, 1):
            value = "" if value is None else str(value)
            cells.append(f'<c r="{cell_ref(column_number, row_number)}" t="inlineStr"><is><t>{escape(value)}</t></is></c>')
        sheet_rows.append(f'<row r="{row_number}">' + "".join(cells) + "</row>")
    worksheet = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                 '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                 + "<sheetData>" + "".join(sheet_rows) + "</sheetData></worksheet>")
    workbook = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                '<sheets><sheet name="報表" sheetId="1" r:id="rId1"/></sheets></workbook>')
    content_types = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                     '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                     '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                     '<Default Extension="xml" ContentType="application/xml"/>'
                     '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                     '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                     '</Types>')
    root_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                 '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                 '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                 '</Relationships>')
    workbook_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                     '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                     '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
                     '</Relationships>')
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        bundle.writestr("[Content_Types].xml", content_types)
        bundle.writestr("_rels/.rels", root_rels)
        bundle.writestr("xl/workbook.xml", workbook)
        bundle.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        bundle.writestr("xl/worksheets/sheet1.xml", worksheet)
    return archive.getvalue()


def xlsx_response_from_csv_response(response: Response, filename: str) -> Response:
    """Convert one of the existing CSV exports to a downloadable XLSX file."""
    return Response(
        xlsx_bytes_from_csv(response.get_data()),
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


CLIENT_BOOK_LAYOUTS = {
    "個案總表": {
        "widths": [10,11,11,10,11,10,10,10,25,10,13.2,10,10,10,10,13.2,13.2,11,13.2,13.2,17.6,11,11,11,28.6,19.8,19.8,13.2,55,13.2,17.6,17.6,13.2,17.6,11,10,13.2,10,13.2,17.6,13.2,15.4,10,10,15.4,15.4,10,10,15.4,11,11,15.4,11,10,13.2,15.4,10,15.4,11,11,11,11,11,26.4,11,10,10,11,15.4,17.6,17.6,13.2,13.2,11,13.2,13.2,11,11,11,11,28.6,11,11,11,10,24.2,24.2,11,11,11,11,13.2,22,22,11,11,11,10,13.2,11,11,11,11,11,10,13.2,11,11,11,11,11,10,13.2,11,11,11,11,11,10,13.2,11,11,11,11,11,11,11,11,11,10,13.2,11,11,11,11],
        "merges": ["A1:EE1","A2:BL2","BM2:BV2","BW2:BZ2","CA2:CC2","CD2:CE2","CF2:CL2","CM2:CU2","CV2:DB2","DC2:DI2","DJ2:DP2","DQ2:DR2","DS2:DT2","DU2:EA2","EB2:ED2","EE2:EE2"],
        "groups": {"A2":"基本資料","BM2":"外籍看護","BW2":"個管聯絡資訊","CA2":"BC碼補助額度","CD2":"服務未遇處理費","CF2":"實際服務紀錄","CM2":"BC碼實際服務紀錄統計","CV2":"G碼實際服務紀錄統計","DC2":"S碼實際服務紀錄統計","DJ2":"O碼實際服務紀錄統計","DQ2":"A碼實際服務紀錄統計","DS2":"R碼實際服務紀錄統計","DU2":"D碼實際服務紀錄統計","EB2":"G碼照顧計畫","EE2":"照顧計畫"},
        "sums": {"CU":["CS","CT"],"CX":["CY","CZ"],"DB":["CZ","DA"],"DE":["DF","DG"],"DI":["DG","DH"],"DL":["DM","DN"],"DP":["DN","DO"],"DW":["DX","DY"],"EA":["DY","DZ"]},
    },
    "服務狀態、身分別變更紀錄": {
        "widths": [10,11,10,11,10,10,13.2,11,10,11,10,20,11,10,20,33,10],
        "merges": ["A1:Q1","A2:I2","J2:L2","M2:Q2"],
        "groups": {"A2":"基本資料","J2":"身分別變更紀錄","M2":"服務狀態變更紀錄"},
        "sums": {},
    },
    "個案總表(以服務項目為主)": {
        "widths": [10,11,11,10,11,10,10,13.2,10,13.2,13.2,13.2,11,11,11,13.2,17.6,10,10,17.6,17.6,17.6,11,17.6,17.6,11,11,11,19.8,11,10,10,11,15.4,17.6,17.6,13.2,13.2,11,13.2,13.2,11,11,11,11,15.4,11,28.6,11,11,11,10,11,11,11,17.6,19.8,11,11,19.8,11,11,11,11,11,10,13.2,11,11,11,13.2,11,11,11,13.2,11,11,11,13.2,11,11,11,11,19.8,11,11,19.8,11,11,11,11,11,10,13.2,11,11,10],
        "merges": ["A1:CS1","A2:AC2","AD2:AM2","AN2:AQ2","AR2:AV2","AW2:AX2","AY2:BC2","BD2:BO2","BP2:BS2","BT2:BW2","BX2:CA2","CB2:CC2","CD2:CE2","CF2:CP2","CQ2:CS2"],
        "groups": {"A2":"基本資料","AD2":"外籍看護","AN2":"個管聯絡資訊","AR2":"BC碼補助額度","AW2":"服務未遇處理費","AY2":"實際服務紀錄","BD2":"BC碼實際服務紀錄統計","BP2":"G碼實際服務紀錄統計","BT2":"S碼實際服務紀錄統計","BX2":"O碼實際服務紀錄統計","CB2":"A碼實際服務紀錄統計","CD2":"R碼實際服務紀錄統計","CF2":"D碼實際服務紀錄統計","CQ2":"照顧計畫"},
        "sums": {"BD":["BE","BH"],"BO":["BM","BN"],"CL":["CM","CN"],"CP":["CN","CO"]},
    },
}


def xlsx_bytes_from_tables(sheet_tables: list[tuple[str, list[list[object]]]]) -> bytes:
    """Build a small, styled XLSX workbook without a spreadsheet dependency.

    The report screen needs a real workbook (not a CSV renamed as XLSX).  This
    writer intentionally keeps the XML simple so it remains usable in the NAS
    image while supporting multiple sheets, merged title rows, frozen headers,
    filters, column widths and the same three-level layout used by Luna's
    exports (title / section / header).
    """
    from xml.sax.saxutils import escape

    def cell_ref(column: int, row: int) -> str:
        value = ""
        number = column
        while number:
            number, remainder = divmod(number - 1, 26)
            value = chr(65 + remainder) + value
        return f"{value}{row}"

    def text(value: object) -> str:
        if value is None:
            return ""
        if isinstance(value, (date, datetime)):
            return value.strftime("%Y-%m-%d")
        if isinstance(value, time):
            return value.strftime("%H:%M")
        return str(value)

    def last_column(column_count: int) -> str:
        return cell_ref(column_count, 1).rstrip("1")

    worksheets: list[str] = []
    sheet_names: list[str] = []
    for sheet_index, (sheet_name, rows) in enumerate(sheet_tables, 1):
        sheet_names.append(sheet_name)
        normalized = [[text(value) for value in row] for row in rows]
        column_count = max([len(row) for row in normalized] or [1])
        layout = CLIENT_BOOK_LAYOUTS.get(sheet_name)
        if layout and len(layout["widths"]) != column_count:
            layout = None
        if layout:
            normalized[1] = [layout["groups"].get(cell_ref(c,2),"") for c in range(1,column_count+1)]
        row_count = max(len(normalized), 1)
        xml_rows = []
        for row_number, values in enumerate(normalized, 1):
            cells = []
            for column_number in range(1, column_count + 1):
                value = values[column_number - 1] if column_number <= len(values) else ""
                # Preserve the grouped header grid.  Luna's exports keep
                # styled blank cells in rows 3-6 so merged headings and
                # column positions remain stable when opened in Excel.
                ref = cell_ref(column_number,row_number)
                if layout and row_number >= 4:
                    col = last_column(column_number)
                    if col in layout["sums"]:
                        left,right = layout["sums"][col]
                        cells.append(f'<c r="{ref}" s="4"><f>{left}{row_number}+{right}{row_number}</f></c>')
                        continue
                    if isinstance(rows[row_number-1][column_number-1] if column_number<=len(rows[row_number-1]) else None,(float,int)) and re.fullmatch(r"-?\d+(?:\.\d+)?",value):
                        cells.append(f'<c r="{ref}" s="4"><v>{value}</v></c>')
                        continue
                if not layout and value == "" and row_number not in {3, 4, 5, 6}:
                    continue
                style = 1 if row_number == 1 else 2 if row_number == 2 else 3 if row_number == 3 else 4
                if value == "":
                    cells.append(f'<c r="{cell_ref(column_number, row_number)}" s="{style}"/>')
                else:
                    cells.append(f'<c r="{cell_ref(column_number, row_number)}" s="{style}" t="inlineStr"><is><t>{escape(value)}</t></is></c>')
            xml_rows.append(f'<row r="{row_number}">' + "".join(cells) + "</row>")
        widths = []
        for column_number in range(1, column_count + 1):
            longest = max((len(row[column_number - 1]) for row in normalized if column_number <= len(row)), default=8)
            widths.append(f'<col min="{column_number}" max="{column_number}" width="{min(max(longest + 2, 10), 42)}" customWidth="1"/>')
        end_ref = f"{last_column(column_count)}{row_count}"
        merges = []
        if layout:
            widths = [f'<col min="{c}" max="{c}" width="{w}" customWidth="1"/>' for c,w in enumerate(layout["widths"],1)]
            merges = [f'<mergeCell ref="{r}"/>' for r in layout["merges"]]
        elif column_count > 1:
            merges.extend([f'<mergeCell ref="A1:{last_column(column_count)}1"/>', f'<mergeCell ref="A2:{last_column(column_count)}2"/>'])
        merge_xml = f'<mergeCells count="{len(merges)}">{"".join(merges)}</mergeCells>' if merges else ""
        filter_xml = f'<autoFilter ref="A3:{end_ref}"/>' if row_count >= 3 else ""
        worksheet = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                     '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                     f'<dimension ref="A1:{end_ref}"/>'
                     '<sheetViews><sheetView workbookViewId="0"><pane ySplit="3" topLeftCell="A4" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
                     '<sheetFormatPr defaultRowHeight="18"/>'
                     f'<cols>{"".join(widths)}</cols><sheetData>{"".join(xml_rows)}</sheetData>{filter_xml}{merge_xml}</worksheet>')
        worksheets.append(worksheet)

    content_overrides = "".join(
        f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for i in range(1, len(worksheets) + 1)
    )
    workbook_sheets = "".join(
        f'<sheet name="{escape(name)}" sheetId="{i}" r:id="rId{i + 1}"/>'
        for i, name in enumerate(sheet_names, 1)
    )
    workbook_rels = "".join(
        f'<Relationship Id="rId{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
        for i in range(1, len(worksheets) + 1)
    )
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
              '<numFmts count="0"/><fonts count="2"><font><sz val="11"/><name val="Arial"/></font><font><b/><sz val="11"/><name val="Arial"/></font></fonts>'
              '<fills count="4"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="D9EAF7"/><bgColor indexed="64"/></patternFill></fill><fill><patternFill patternType="solid"><fgColor rgb="5B9BD5"/><bgColor indexed="64"/></patternFill></fill></fills>'
              '<borders count="2"><border/><border><left style="thin"/><right style="thin"/><top style="thin"/><bottom style="thin"/></border></borders>'
              '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
              '<cellXfs count="5"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/><xf numFmtId="0" fontId="1" fillId="3" borderId="1" applyAlignment="1"><alignment horizontal="center" vertical="center"/></xf><xf numFmtId="0" fontId="1" fillId="2" borderId="1" applyAlignment="1"><alignment horizontal="left" vertical="center"/></xf><xf numFmtId="0" fontId="1" fillId="3" borderId="1" applyAlignment="1"><alignment horizontal="center" vertical="center" wrapText="1"/></xf><xf numFmtId="0" fontId="0" fillId="0" borderId="1" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf></cellXfs>'
              '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        bundle.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>' + content_overrides + '</Types>')
        bundle.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        bundle.writestr("xl/workbook.xml", f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>{workbook_sheets}</sheets></workbook>')
        bundle.writestr("xl/_rels/workbook.xml.rels", f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>{workbook_rels}</Relationships>')
        bundle.writestr("xl/styles.xml", styles)
        for index, worksheet in enumerate(worksheets, 1):
            bundle.writestr(f"xl/worksheets/sheet{index}.xml", worksheet)
    return archive.getvalue()


CLIENT_SUMMARY_HEADERS = [
    "編號", "目前狀態", "個案來源", "案號", "衛福案號", "分類", "姓名", "性別", "出生年月日", "年齡", "身分證字號", "電話", "身高", "體重", "小腿圍", "原住民身份", "原住民族別", "常用語言", "CMS等級", "福利身份別", "補助比例(%)", "計價類別", "失能等級", "障礙等級", "請外勞照護或領有特照津貼", "身障類別(新制)", "身障類別(舊制)", "身障項目別", "是否具備身心障礙失智症手冊/證明或CDR1分以上", "主要照顧者", "主要照顧者關係", "主要照顧者年齡", "次要照顧者", "次要照顧者關係", "主責督導", "副督導", "主責居服員", "代理人", "代理人電話", "代理人手機號碼", "代理人地址", "個案戶籍縣市", "鄉鎮區", "里別", "個案戶籍地址", "個案居住縣市", "鄉鎮區", "里別", "個案居住地址", "居住狀況", "帳單地址", "個案教育程度", "罹患疾病", "疾病史", "行為與情緒", "申請服務種類", "備註", "服務開始時間", "暫停日期", "暫停備註", "結案日期", "結案原因", "結案備註", "機構到案家距離(km)", "護照號碼", "國籍", "性別", "工作縣市", "核准招募文號", "最新聘僱函文號", "聘僱函核准日期", "工作起始日", "契約期滿日", "建立日期", "A單位名稱", "A個管姓名", "聯絡電話", "電子郵件", "給付額度", "計價類別", "請外勞照護或領有特照津貼", "拒絕次數", "民眾負擔", "排班時數", "居服員", "服務項目總數(補助)", "服務項目總數(自費)", "補助人次", "自費人次", "服務天數", "服務項目", "服務總次數", "服務總次數(補助)", "服務總次數(自費)", "使用額度", "補助金額", "民眾負擔", "自費", "民眾總花費", "服務項目", "服務次數", "使用額度", "補助金額", "民眾負擔", "自費", "民眾總花費", "服務項目", "服務次數", "使用額度", "補助金額", "民眾負擔", "自費", "民眾總花費", "服務項目", "服務次數", "使用額度", "補助金額", "民眾負擔", "自費", "民眾總花費", "服務次數", "給付價格", "服務次數", "給付價格", "服務項目", "服務次數", "使用額度", "補助金額", "民眾負擔", "自費", "民眾總花費", "分配年度", "可用數量", "使用組數", "服務項目",
]
CLIENT_STATUS_HEADERS = ["編號", "目前狀態", "案號", "衛福案號", "姓名", "性別", "身分證字號", "主責督導", "副督導", "日期", "身分別", "異動狀態", "日期", "狀態", "異動狀態", "原因", "備註"]
CLIENT_SERVICE_HEADERS = [
    "編號", "目前狀態", "個案來源", "案號", "衛福案號", "姓名", "性別", "出生年月日", "年齡", "身分證字號", "CMS等級", "福利身份別", "補助比例", "失能程度", "身障類別", "主要照顧者", "主要照顧者關係", "督導員", "代理人", "代理人聯絡電話", "戶籍地址(市)", "戶籍地址(區)", "戶籍地址", "居住地址(市)", "居住地址(區)", "居住地址", "居住狀況", "帳單地址", "案家距離(km)", "護照號碼", "國籍", "性別", "工作縣市", "核准招募文號", "最新聘僱函文號", "聘僱函核准日期", "工作起始日", "契約期滿日", "建立日期", "A單位名稱", "A個管姓名", "聯絡電話", "電子郵件", "給付額度", "補助金額", "民眾部份負擔", "計價類別", "請外勞照護或領有特照津貼", "拒絕次數", "民眾負擔", "排班時數", "居服員", "補助人次", "自費人次", "服務天數", "服務次數(總)", "服務次數(補助)", "服務項目", "服務次數", "服務次數(自費)", "服務項目", "服務次數", "使用額度", "補助金額", "民眾負擔", "自費", "民眾總花費", "服務次數", "使用額度", "補助金額", "民眾總花費", "服務次數", "使用額度", "補助金額", "民眾總花費", "服務次數", "使用額度", "補助金額", "民眾總花費", "服務次數", "給付價格", "服務次數", "給付價格", "服務次數(補助)", "服務項目", "服務次數", "服務次數(自費)", "服務項目", "服務次數", "使用額度", "補助金額", "民眾負擔", "自費", "民眾總花費", "照顧服務", "服務數量", "備註",
]
SERVICE_RECORD_HEADERS = ["編號", "案號", "服務項目代碼", "服務項目類別", "身分證字號", "姓名", "服務日期", "服務類別\n1.補助\n2.自費", "項目服務次數", "一般/原民區或離島", "項目單價", "申報費用\n(S)+(A)", "部分負擔比例", "部分負擔費用\n(S)", "補助比例", "申請(補助)費用\n(A)", "民眾自費金額", "服務單位", "排班紀錄", "", "", "", "", "", ""]
SERVICE_RECORD_SUBHEADERS = ["", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "居服員姓名", "加班類型", "服務狀態", "排班日期", "排班日期(日)", "排班時間", "排班時間長度(分)"]


def _report_date(value: object) -> str:
    if isinstance(value, (date, datetime)):
        return value.strftime("%Y-%m-%d")
    return str(value or "")


def _report_age(birth_date: date | None) -> str:
    if not birth_date:
        return ""
    today = date.today()
    return str(today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day)))


def _client_extra(client_id: int) -> dict[str, str]:
    try:
        value = setting_value("client-extra", str(client_id), "{}")
        return json.loads(value or "{}") if value else {}
    except (TypeError, ValueError, json.JSONDecodeError):
        return {}


def _employee_extra(employee_id: int) -> dict[str, str]:
    try:
        value = setting_value("employee-extra", str(employee_id), "{}")
        return json.loads(value or "{}") if value else {}
    except (TypeError, ValueError, json.JSONDecodeError):
        return {}


def _document_payload(content: str) -> dict[str, object]:
    """Read structured document content while keeping legacy free text usable."""
    try:
        payload = json.loads(content or "")
        if isinstance(payload, dict) and isinstance(payload.get("fields"), dict):
            return {"fields": payload.get("fields", {}), "notes": str(payload.get("notes") or "")}
    except (TypeError, ValueError, json.JSONDecodeError):
        pass
    return {"fields": {}, "notes": content or ""}


def report_query(model, filters):
    """Constrain the underlying rows, including queries that build secondary sheets."""
    query = model.query
    client_col = Client.id if model is Client else getattr(model, "client_id", None)
    employee_col = Employee.id if model is Employee else getattr(model, "employee_id", None)
    if client_col is not None:
        clients = db.select(Client.id)
        for key, field in (("client_id", Client.id), ("supervisor", Client.main_supervisor),
                           ("deputy", Client.deputy_supervisor)):
            if filters.get(key):
                clients = clients.where(field == filters[key])
        if filters.get("category"):
            clients = clients.join(ClientProfile).where(ClientProfile.category == filters["category"])
        for key in ("id_no", "exclude"):
            if filters.get(key):
                ids = re.split(r"[，,、;\s]+", filters[key])
                clients = clients.where(Client.id_no.in_(ids) if key=="id_no" else ~Client.id_no.in_(ids))
        for key in ("age_min","age_max"):
            if filters.get(key):
                today = date.today()
                year = today.year - int(filters[key])
                cutoff = date(year, today.month, min(today.day, monthrange(year, today.month)[1]))
                test = ClientProfile.birth_date <= cutoff if key=="age_min" else ClientProfile.birth_date > cutoff
                clients = clients.where(Client.id.in_(db.select(ClientProfile.client_id).where(test)))
        if filters.get("disability_only"):
            clients = clients.where(~Client.disability.in_(["","無","否","無身障"]))
        if any(filters.get(k) for k in ("client_id","supervisor","deputy","category","id_no","exclude","age_min","age_max","disability_only")):
            query = query.filter(client_col.in_(clients))
    if employee_col is not None:
        employees = db.select(Employee.id)
        for key, field in (("employee_id", Employee.id), ("visit_worker", Employee.id),
                           ("worker_supervisor", Employee.supervisor), ("worker_category", Employee.category),
                           ("salary_type", Employee.salary_type), ("employee_status", Employee.status)):
            if filters.get(key):
                employees = employees.where(field == filters[key])
        if filters.get("worker_deputy"):
            employees = employees.join(EmployeeProfile).where(EmployeeProfile.deputy_supervisor == filters["worker_deputy"])
        if filters.get("hire_year"):
            employees = employees.where(db.func.strftime("%Y", Employee.hire_date) == filters["hire_year"])
        if any(filters.get(k) for k in ("employee_id","visit_worker","worker_supervisor","worker_category",
                                        "salary_type","employee_status","worker_deputy","hire_year")):
            query = query.filter(employee_col.in_(employees))
    if hasattr(model, "service_item_id") and (filters.get("codes") or filters.get("funding")):
        items = db.select(ServiceItem.id)
        if filters.get("codes"):
            items = items.where(db.func.substr(ServiceItem.code, 1, 1).in_(filters["codes"]))
        if filters.get("funding"):
            items = items.where(ServiceItem.item_type=="自費" if filters["funding"]=="自費" else ServiceItem.item_type!="自費")
        query = query.filter(model.service_item_id.in_(items))
    if model is Attendance and filters.get("codes") and filters.get("from"):
        worked = report_query(ServiceRecord, filters).filter(
            ServiceRecord.employee_id == Attendance.employee_id, ServiceRecord.service_date == Attendance.work_date)
        planned = report_query(Schedule, filters).filter(
            Schedule.employee_id == Attendance.employee_id, Schedule.service_date == Attendance.work_date)
        if set(filters["codes"]) != set("ABGSCRDO"):
            query = query.filter(db.or_(worked.exists(),planned.exists()))
    if model is HealthRecord and filters.get("vaccine"):
        query = query.filter(HealthRecord.record_type==filters["vaccine"])
    return query


def client_summary_zip_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    """Create Luna's two-workbook 個案總表 export for one report job."""
    query = report_query(Client, filters)
    statuses = [{"暫停服務": "暫停"}.get(value, value) for value in filters.get("status", [])]
    if statuses:
        query = query.filter(Client.status.in_(statuses))
    if filters.get("supervisor"):
        query = query.filter(Client.main_supervisor == filters["supervisor"])
    if filters.get("service_start"):
        query = query.filter(Client.service_start >= parse_date(filters["service_start"]))
    if filters.get("service_end"):
        query = query.filter(Client.service_start <= parse_date(filters["service_end"]))
    if filters.get("records_only"):
        query = query.filter(Client.id.in_(db.select(ServiceRecord.client_id).where(
            ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end)))
    clients = query.order_by(Client.case_no).all()
    records = report_query(ServiceRecord, filters).filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end).order_by(ServiceRecord.service_date, ServiceRecord.id).all()
    records_by_client: dict[int, list[ServiceRecord]] = {}
    for record in records:
        records_by_client.setdefault(record.client_id, []).append(record)
    organization = setting_value("organization", "name", "") or ((Institution.query.first().name if Institution.query.first() else ""))
    summary_rows: list[list[object]] = []
    service_rows: list[list[object]] = []
    regional = {int(r.key):int(r.value) for r in AppSetting.query.filter_by(section="regional-price") if r.key.isdigit() and r.value.isdigit()}
    for index, client in enumerate(clients, 1):
        basis = setting_value("client-payment-basis", str(client.id), "一般價格") if filters.get("price_mode") == "實際" else "一般價格"
        def unit_price(record):
            if "原民" in basis or "離島" in basis:
                if record.service_item_id not in regional:
                    raise ValueError(f"服務碼 {record.service_item.code} 缺少原民／離島單價，請先在服務項目建議時間設定。")
                return regional[record.service_item_id]
            return record.service_item.price or 0
        profile = getattr(client, "profile", None)
        extra = _client_extra(client.id)
        own_records = records_by_client.get(client.id, [])
        service_items: dict[str, int] = {}
        employee_names: list[str] = []
        for record in own_records:
            code = record.service_item.code if record.service_item else ""
            service_items[code] = service_items.get(code, 0) + (record.quantity or 0)
            if record.employee and record.employee.name not in employee_names:
                employee_names.append(record.employee.name)
        total_minutes = sum(record.minutes or 0 for record in own_records)
        total_amount = sum((record.quantity or 0) * unit_price(record) for record in own_records if record.service_item)
        service_text = ", ".join(f"{code} x {quantity}" for code, quantity in service_items.items())
        latest_plan = CarePlan.query.filter_by(client_id=client.id).order_by(CarePlan.effective_from.desc()).first()
        history = ClientStatusHistory.query.filter_by(client_id=client.id).order_by(ClientStatusHistory.start_date).all()
        paused = next((row for row in reversed(history) if row.status == "暫停"), None)
        closed = next((row for row in reversed(history) if row.status == "結案"), None)
        city = getattr(profile, "city", "") if profile else ""
        district = getattr(profile, "district", "") if profile else ""
        village = getattr(profile, "village", "") if profile else ""
        address = getattr(profile, "registered_address", "") if profile and hasattr(profile, "registered_address") else ""
        if not address:
            address = extra.get("registered_address", "") or client.address
        service_address = extra.get("service_address", "") or client.address
        row = [
            index, client.status, getattr(profile, "source", "") if profile else "", client.case_no, getattr(profile, "ministry_case_no", "") if profile else "", getattr(profile, "category", "") if profile else "", client.name, client.gender, _report_date(getattr(profile, "birth_date", None) if profile else None), _report_age(getattr(profile, "birth_date", None) if profile else None), client.id_no, client.phone, getattr(profile, "height", "") if profile else "", getattr(profile, "weight", "") if profile else "", getattr(profile, "calf_size", "") if profile else "", extra.get("indigenous_status", ""), extra.get("indigenous_group", ""), getattr(profile, "language", "") if profile else "", client.cms_level, getattr(profile, "welfare_type", "") if profile else "", extra.get("subsidy_percent", ""), basis, extra.get("disability_level", ""), client.disability, extra.get("foreign_care", "無"), extra.get("disability_categories", ""), extra.get("disability_old", ""), extra.get("disability_item", ""), extra.get("dementia", "否"), getattr(profile, "contact_name", "") if profile else "", getattr(profile, "contact_relation", "") if profile else "", extra.get("contact_age", ""), getattr(profile, "caregiver_name", "") if profile else "", getattr(profile, "caregiver_relation", "") if profile else "", client.main_supervisor, client.deputy_supervisor, ", ".join(employee_names), extra.get("agent_name", ""), extra.get("agent_phone_home", ""), extra.get("agent_phone", ""), extra.get("agent_address", ""), city, district, village, address, city, district, village, service_address, getattr(profile, "living_status", "") if profile else "", extra.get("bill_address", ""), getattr(profile, "education", "") if profile else "", extra.get("disease_history", "") if profile else "", getattr(profile, "disease_history", "") if profile else "", extra.get("behavior", ""), extra.get("application_services", ""), client.notes, _report_date(client.service_start), _report_date(paused.start_date if paused else None), paused.notes if paused else "", _report_date(closed.start_date if closed else None), closed.reason if closed else "", closed.notes if closed else "", extra.get("distance_km", ""), extra.get("passport_no", ""), extra.get("nationality", ""), client.gender, extra.get("work_city", ""), extra.get("recruit_no", ""), extra.get("employment_letter_no", ""), extra.get("employment_letter_date", ""), extra.get("work_start_date", ""), extra.get("contract_end_date", ""), "", organization, extra.get("case_manager", ""), extra.get("contact_phone", ""), extra.get("email", ""), latest_plan.approved_amount if latest_plan else "", "一般價格", extra.get("foreign_care", "無"), 0, 0, round(total_minutes / 60, 2), ", ".join(employee_names), len(service_items), 0, sum(1 for record in own_records if record.quantity), 0, len({record.service_date for record in own_records}), service_text, sum(record.quantity or 0 for record in own_records), sum(record.quantity or 0 for record in own_records), 0, "", total_amount, 0, 0, total_amount,
        ]
        row.extend(["", 0, "", 0, 0, 0, 0, "", 0, "", 0, 0, 0, 0, "", 0, "", 0, 0, 0, "", 0, 0, 0, 0, 0, 0, "", 0, "", 0, 0, "", 0, "", 0, "", 0, 0, 0, 0, 0, "", "", "", "",])
        summary_rows.append(row[:len(CLIENT_SUMMARY_HEADERS)])
        for record_index, record in enumerate(own_records):
            service_rows.append([
                index if record_index == 0 else "", client.status, getattr(profile, "source", "") if profile else "", client.case_no, getattr(profile, "ministry_case_no", "") if profile else "", client.name, client.gender, _report_date(getattr(profile, "birth_date", None) if profile else None), _report_age(getattr(profile, "birth_date", None) if profile else None), client.id_no, client.cms_level, getattr(profile, "welfare_type", "") if profile else "", extra.get("subsidy_percent", ""), extra.get("disability_level", ""), client.disability, getattr(profile, "contact_name", "") if profile else "", getattr(profile, "contact_relation", "") if profile else "", client.main_supervisor, extra.get("agent_name", ""), extra.get("agent_phone", ""), city, district, address, city, district, service_address, getattr(profile, "living_status", "") if profile else "", extra.get("bill_address", ""), extra.get("distance_km", ""), extra.get("passport_no", ""), extra.get("nationality", ""), client.gender, extra.get("work_city", ""), "", "", "", "", "", "", organization, extra.get("case_manager", ""), extra.get("contact_phone", ""), extra.get("email", ""), latest_plan.approved_amount if latest_plan else "", (record.quantity or 0) * unit_price(record) if record.service_item else 0, 0, basis, extra.get("foreign_care", "無"), 0, 0, round((record.minutes or 0) / 60, 2), record.employee.name if record.employee else "", record.quantity or 0, 0, 1, 0, 1, record.quantity or 0, record.quantity or 0, record.service_item.code if record.service_item else "", record.quantity or 0, 0, record.service_item.code if record.service_item else "", record.quantity or 0, "", 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, record.service_item.code if record.service_item else "", record.quantity or 0, 0, "", record.quantity or 0, "", 0, "", "", record.notes or "",
            ][:len(CLIENT_SERVICE_HEADERS)])
    if not service_rows:
        service_rows = [["", c.status, "", c.case_no, "", c.name] + [""] * (len(CLIENT_SERVICE_HEADERS) - 6) for c in clients]
    first_book = [
        ("個案總表", [
            [f"{job.year_month.replace('-', '年')}月 個案總表"],
            ["基本資料"],
            CLIENT_SUMMARY_HEADERS,
            *summary_rows,
        ]),
        ("服務狀態、身分別變更紀錄", [
            [f"{job.year_month.replace('-', '年')}月 個案總表"],
            ["基本資料", "", "", "", "", "", "", "", "", "身分別變更紀錄", "", "", "服務狀態變更紀錄"],
            CLIENT_STATUS_HEADERS,
            *[
                [index, client.status, client.case_no, getattr(client.profile, "ministry_case_no", "") if getattr(client, "profile", None) else "", client.name, client.gender, client.id_no, client.main_supervisor, client.deputy_supervisor, _report_date(history.start_date) if history else "", getattr(client.profile, "welfare_type", "") if getattr(client, "profile", None) else "", "", _report_date(history.start_date) if history else "", history.status if history else "", "", history.reason if history else "", history.notes if history else ""]
                for index, client in enumerate(clients, 1)
                for history in ([*ClientStatusHistory.query.filter_by(client_id=client.id).order_by(ClientStatusHistory.start_date).all()] or [None])
            ],
        ]),
    ]
    second_book = [("個案總表(以服務項目為主)", [[f"{job.year_month.replace('-', '年')}月 個案總表"], ["基本資料"], CLIENT_SERVICE_HEADERS, *service_rows])]
    archive = io.BytesIO()
    stem = f"{job.year_month.replace('-', '年')}月_個案總表"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        bundle.writestr(f"{stem}.xlsx", xlsx_bytes_from_tables(first_book))
        bundle.writestr(f"{stem}(以服務項目為主).xlsx", xlsx_bytes_from_tables(second_book))
    return archive.getvalue()


def service_record_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    """Create the detailed 25-column workbook used by Luna's service export."""
    query = report_query(ServiceRecord, filters).join(Client).join(Employee).join(ServiceItem).filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end)
    if filters.get("supervisor"):
        query = query.filter(Client.main_supervisor == filters["supervisor"])
    records = query.order_by(ServiceRecord.service_date, ServiceRecord.id).all()
    organization = setting_value("organization", "name", "")
    rows: list[list[object]] = []
    for index, record in enumerate(records, 1):
        schedule = record.schedule
        quantity = record.quantity or 0
        price = record.service_item.price if record.service_item else 0
        amount = quantity * price
        burden_ratio = 0.05
        burden = round(amount * burden_ratio)
        start_time = getattr(schedule, "start_time", None) if schedule else record.checkin_time
        end_time = getattr(schedule, "end_time", None) if schedule else record.checkout_time
        duration = record.minutes or 0
        time_range = f"{start_time.strftime('%H:%M') if start_time else ''} ~ {end_time.strftime('%H:%M') if end_time else ''}"
        rows.append([
            index, record.client.case_no, record.service_item.code if record.service_item else "", record.service_item.name if record.service_item else "", record.client.id_no, record.client.name, _report_date(record.service_date), "補助" if (record.service_item and record.service_item.item_type != "自費") else "自費", quantity, "一般價格", price, amount, burden_ratio, burden, 1 - burden_ratio, amount - burden, 0, organization, record.employee.name if record.employee else "", "正常班", record.status, _report_date(schedule.service_date if schedule else record.service_date), schedule.service_date.day if schedule else record.service_date.day, time_range, duration,
        ])
    if filters.get("include_unscheduled", True):
        scheduled_ids = {record.schedule_id for record in records if record.schedule_id}
        schedules = report_query(Schedule, filters).join(Client).join(Employee).join(ServiceItem).filter(Schedule.service_date >= month_start, Schedule.service_date < month_end).order_by(Schedule.service_date, Schedule.id).all()
        for schedule in schedules:
            if schedule.id in scheduled_ids:
                continue
            if filters.get("supervisor") and schedule.client.main_supervisor != filters["supervisor"]:
                continue
            rows.append([
                len(rows) + 1, schedule.client.case_no, schedule.service_item.code if schedule.service_item else "", schedule.service_item.name if schedule.service_item else "", schedule.client.id_no, schedule.client.name, _report_date(schedule.service_date), "補助" if (schedule.service_item and schedule.service_item.item_type != "自費") else "自費", schedule.quantity or 0, "一般價格", schedule.service_item.price if schedule.service_item else 0, 0, "", 0, "", 0, 0, organization, schedule.employee.name if schedule.employee else "", "正常班", schedule.status, _report_date(schedule.service_date), schedule.service_date.day, f"{schedule.start_time.strftime('%H:%M') if schedule.start_time else ''} ~ {schedule.end_time.strftime('%H:%M') if schedule.end_time else ''}", int((datetime.combine(date.today(), schedule.end_time) - datetime.combine(date.today(), schedule.start_time)).total_seconds() / 60) if schedule.start_time and schedule.end_time else 0,
            ])
    title = f"{job.year_month.replace('-', '年')}月 服務紀錄"
    return xlsx_bytes_from_tables([("服務紀錄總表", [[title], ["服務紀錄", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "服務詳細記錄"], SERVICE_RECORD_HEADERS, SERVICE_RECORD_SUBHEADERS, *rows])])


def salary_segments(records, settings):
    """Use elapsed minutes per employee/day, even when a service crosses a rate boundary."""
    from decimal import Decimal
    defaults = ((1,1,1.34,1.67),(1,1,1.34,1.67),(1.34,1.67,2.67,2.67),(1,1,2,2))
    rates = []
    for i, row in enumerate(defaults):
        values = []
        for j, fallback in enumerate(row):
            rate = Decimal(str(settings.get(f"rate_{i}_{j}") or fallback))
            if not rate.is_finite() or rate < 0:
                raise ValueError("請確認薪資倍率。")
            values.append(rate)
        rates.append(values)
    elapsed, result = {}, {}
    for rec in sorted(records, key=lambda x: (x.service_date, x.checkin_time, getattr(x,"id",0))):
        key = (rec.employee_id, rec.service_date)
        start = elapsed.get(key, 0)
        end = start + max(0, rec.minutes or 0)
        elapsed[key] = end
        label = (rec.schedule.overtime_type if rec.schedule else "") or "平日"
        kind = next((i for i, name in enumerate(("平日","國定假日","休息日","例假日")) if label.startswith(name)), 0)
        regular = max(0, min(end,480)-start) if label in ("平日","平日班","正常班") else 0
        weighted = Decimal(0)
        for j, (lo,hi) in enumerate(((0,120),(120,480),(480,600),(600,end))):
            weighted += max(0, min(end,hi)-max(start,lo)) * rates[kind][j]
        pay = weighted * Decimal(str(rec.employee.hourly_rate or 0)) / 60
        result[id(rec)] = (regular, end-start-regular, pay)
    return result


def salary_base(employee, records, segments):
    if employee.salary_type == "月薪制":
        return employee.monthly_salary
    return round(sum(segments[id(rec)][2] for rec in records))


def salary_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    """Create Luna's four-sheet 107年新制薪資 workbook."""
    query = (report_query(ServiceRecord, filters).join(Client).join(Employee).join(ServiceItem)
             .filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end))
    if filters.get("supervisor"):
        query = query.filter(Client.main_supervisor == filters["supervisor"])
    records = query.order_by(ServiceRecord.service_date, ServiceRecord.id).all()
    employees = report_query(Employee, filters).order_by(Employee.code).all()
    leaves = (report_query(LeaveRecord, filters).join(Employee).filter(LeaveRecord.start_date < month_end, LeaveRecord.end_date >= month_start)
              .order_by(LeaveRecord.start_date, LeaveRecord.id).all())
    if filters.get("planned"):
        records = planned_report_rows(filters, month_start, month_end)
    if filters.get("salary_type") in ("月薪制","時薪制"):
        employees = [e for e in employees if e.salary_type == filters["salary_type"]]
        selected = {e.id for e in employees}
        records = [r for r in records if r.employee_id in selected]
        leaves = [r for r in leaves if r.employee_id in selected]
    leaves = [r for r in leaves if r.status == "已核准" and not (r.timing and r.timing.revoked_at)]
    def absence(x):
        days = (min(x.end_date, month_end-timedelta(days=1))-max(x.start_date,month_start)).days+1
        if days == 1 and x.start_date == x.end_date and x.timing and x.timing.start_time and x.timing.end_time:
            delta = datetime.combine(x.end_date,x.timing.end_time)-datetime.combine(x.start_date,x.timing.start_time)
            return max(0, int(delta.total_seconds()/60))
        return days*480

    values = {row.key: row.value for row in AppSetting.query.filter_by(section="payroll")}
    segments = salary_segments(records, values)
    labor = max(0, safe_int(values.get("labor_insurance")))
    health = max(0, safe_int(values.get("health_insurance")))
    org = setting_value("organization", "name", "")
    month_label = f"{job.year_month.replace('-', '年')}月"

    def row(size: int) -> list[object]:
        return [""] * size

    def put(target: list[object], values: dict[int, object]) -> None:
        for index, value in values.items():
            if index < len(target): target[index] = value

    def salary_headers() -> list[list[object]]:
        h = [row(141) for _ in range(4)]
        put(h[0], {0:"序",1:"員工編號",2:"分類",3:"姓名",4:"薪資帳號",5:"銀行帳號",6:"主責督導",7:"性別",8:"B碼時薪",9:"G碼/S碼時薪",10:"轉場費計算 (計次)",21:"B碼",42:"G碼/S碼",83:"勞保費",84:"健保費",97:"總計\n(W)+(T)+(O) + 加給-代扣",98:"服務紀錄\nB碼金額\n(含自費項目)",99:"服務紀錄\nG+S碼金額\n(含自費項目)",100:"服務紀錄\nB+G+S碼金額\n(含自費項目)",101:"請假時數 (當月/年度累計至當月止)"})
        for i, value in enumerate(["平日次數","假日次數","國定假日次數","每次時間(分)","平日每次轉場薪資","假日每次轉場薪資","國定假日每次轉場薪資"], 10): h[1][i] = value
        for i, value in enumerate(["平日轉場費 / (T1)","假日轉場費 / (T2)","國定假日轉場費 / (T3)"], 18): h[1][i] = value
        wage = ["平日班時數 / (以分計算)","平日班時數 / (以時計算)","平日薪資 / (W1)","平日加班時數 / (以分計算)","平日加班時數 / (以時計算)","平日加班費 / (O1)","休日加班時數 / (以分計算)","休日加班時數 / (以時計算)","休日加班費 / (O2)","例假平日時數 / (以分計算)","例假平日時數 / (以時計算)","例假日平日薪 / (W3)","例假加班時數 / (以分計算)","例假加班時數 / (以時計算)","例假加班費 / (O3)","國定加班時數 / (以分計算)","國定加班時數 / (以時計算)","國定平日薪 / (W4)","國定加班時數 / (以分計算)","國定加班時數 / (以時計算)","國定加班費 / (O4)"]
        for i, value in enumerate(wage): h[1][21+i] = value; h[1][42+i] = value.replace("W1","W2").replace("O1","O5").replace("O2","O6")
        for i, value in enumerate(["特休","事假","病假","生理假","婚假","喪假","公假","公傷假","產假","產檢假","陪產假","家庭照顧假","防疫照顧假","防災假","防疫隔離假","防疫事假","疫苗接種假","歲時祭儀","謀職假","其他"]): h[1][101+i*2] = value
        return h

    def detail_headers(total: bool) -> list[list[object]]:
        h = [row(92) for _ in range(4)]
        put(h[0], {0:"序",1:"員工編號",2:"分類",3:"姓名",4:"主責督導",5:"B碼時薪",6:"G碼/S碼時薪",7:"轉場費計算 (計次)" if total else "日期",8:"轉場費計算 (計次)" if not total else "",14:"加班類型",15:"服務個案",16:"個案主責督導",17:"身分別",18:"服務時間(分)",19:"平日班時數(分)",20:"本薪",21:"加班時數(分)",22:"加班費",23:"B碼時數",39:"B碼薪資",56:"G碼/S碼時數",72:"G碼/S碼薪資",89:"服務紀錄 / B碼金額 / (含自費項目)",90:"服務紀錄 / G+S碼金額 / (含自費項目)",91:"服務紀錄 / B+G+S碼金額 / (含自費項目)"})
        if total:
            for i, value in enumerate(["平日次數","假日次數","國定假日次數","每次時間(分)","平日每次轉場薪資","假日每次轉場薪資","國定假日每次轉場薪資"], 7): h[1][i] = value
        else:
            h[1][9], h[1][10], h[1][11], h[1][13] = "每次時間(分)", "交通時間小計 (分)", "每次轉場薪資", "轉場費"
        for start in (23,56):
            for offset, value in enumerate(["平日","國定假日","例假日","休假日"]): h[1][start+offset*4] = value
            for offset in range(16): h[2][start+offset] = ["0~2 / 小時","3~8 / 小時","9~10 / 小時","11~12 / 小時"][offset % 4]
        return h

    by_employee: dict[int, list[ServiceRecord]] = {}
    for record in records: by_employee.setdefault(record.employee_id, []).append(record)
    rules = PayrollSetting.query.filter_by(active=True).all()
    allowance = sum(x.amount for x in rules if x.setting_type == "加給")
    deduction = sum(x.amount for x in rules if x.setting_type == "預扣")
    deduction += labor + health
    def shift_type(record):
        kind = record.schedule.overtime_type if record.schedule else None
        return "正常班" if kind in (None, "", "平日", "平日班") else kind

    summary_rows, total_rows = [], []
    for number, employee in enumerate(employees, 1):
        own = by_employee.get(employee.id, [])
        b = [x for x in own if x.service_item and (x.service_item.code or "").startswith("B")]
        gs = [x for x in own if x not in b]
        bm, gm = sum(x.minutes or 0 for x in b), sum(x.minutes or 0 for x in gs)
        ba = sum((x.quantity or 0) * (x.service_item.price or 0) for x in b if x.service_item)
        ga = sum((x.quantity or 0) * (x.service_item.price or 0) for x in gs if x.service_item)
        minutes, base = bm + gm, salary_base(employee, own, segments)
        sr = row(141); put(sr, {0:number,1:employee.code,2:employee.category,3:employee.name,6:employee.supervisor,7:employee.gender,8:employee.hourly_rate,9:employee.hourly_rate,21:bm,22:round(bm/60,2),23:round(ba or bm/60*employee.hourly_rate,2),42:gm,43:round(gm/60,2),44:round(ga or gm/60*employee.hourly_rate,2),83:labor,84:health,97:max(0,round(base+allowance-deduction,2)),98:round(ba,2),99:round(ga,2),100:round(ba+ga,2)})
        leave_minutes = sum(absence(x) for x in leaves if x.employee_id == employee.id)
        sr[101] = round(leave_minutes/60,2); summary_rows.append(sr)
        overtime = sum(segments[id(x)][1] for x in own)
        tr = row(92); put(tr, {0:number,1:employee.code,2:employee.category,3:employee.name,4:employee.supervisor,5:employee.hourly_rate,6:employee.hourly_rate,18:minutes,19:minutes-overtime,20:round(base,2),21:overtime,23:bm,39:round(ba or bm/60*employee.hourly_rate,2),56:gm,72:round(ga or gm/60*employee.hourly_rate,2),89:round(ba,2),90:round(ga,2),91:round(ba+ga,2)}); total_rows.append(tr)
    daily_rows = []
    for number, record in enumerate(records, 1):
        e, code = record.employee, record.service_item.code if record.service_item else ""; amount = (record.quantity or 0) * (record.service_item.price or 0) if record.service_item else 0; is_b = code.startswith("B"); dr = row(92)
        shift = shift_type(record)
        duration = record.minutes or 0
        regular, overtime, pay = segments[id(record)]
        put(dr, {0:number,1:e.code,2:e.category,3:e.name,4:e.supervisor,5:e.hourly_rate,6:e.hourly_rate,7:record.service_date,8:0,9:15,10:0,11:0,12:0,13:0,14:shift,15:record.client.name,16:record.client.main_supervisor,17:getattr(record.client.profile, "welfare_type", "") or "一般",18:duration,19:regular,21:overtime,20:round(float(pay),2),23 if is_b else 56:record.minutes or 0,39 if is_b else 72:amount,89:amount if is_b else 0,90:0 if is_b else amount,91:amount}); daily_rows.append(dr)
    leave_rows = [[x.employee.code,x.employee.category,x.employee.name,x.employee.supervisor,x.start_date,"",x.leave_type,absence(x),"","",x.notes or ""] for x in leaves] or [["","","","","","","","","","",""]]
    title = f"{org}\n{month_label} 照顧及專業服務"
    sheets = [("薪資表(時薪)", [[title],[f"{month_label} 照顧及專業服務 員工薪資表(時薪制)"],*salary_headers(),*summary_rows]), ("每日明細 (時薪)", [[title],[f"{month_label} 照顧及專業服務 每日明細(時薪制)"],*detail_headers(False),*daily_rows]), ("請假明細(時薪)", [[title],[f"{month_label} 照顧及專業服務 員工請假紀錄(時薪制)"],["員工編號","分類","員工姓名","主責督導","日期","時段","假別","請假時數(分)","案主姓名","代理人","備註"],*leave_rows]), ("明細總計 (時薪)", [[title],[f"{month_label} 照顧及專業服務 明細總計(時薪制)"],*detail_headers(True),*total_rows])]
    if "salary_pages" in filters:
        sheets = [sheets[0]] + [sheet for key,sheet in zip(("daily","leave","total"),sheets[1:]) if key in filters["salary_pages"]]
    if filters.get("salary_type") == "月薪制":
        sheets = [(title.replace("時薪","月薪"), [rows[0],[rows[1][0].replace("時薪制","月薪制")],*rows[2:]]) for title,rows in sheets]
    return xlsx_bytes_from_tables(sheets)


PERFORMANCE_CODES = "AA03,AA04,AA05(舊),AA05,AA06,AA07(舊),AA07,AA08,AA09,AA10,AA11,BA01(舊),BA01,BA02(舊),BA02,BA02(2),BA02(3),BA03,BA04,BA05,BA05-1,BA05-2,BA06,BA07,BA08,BA09,BA09(績效為申報金額的三分之一),BA09a(績效為申報金額的三分之一),BA10,BA11,BA12,BA13,BA13(BA13a),BA13a,BA14(舊),BA14,BA15-1,BA15-2,BA16-1,BA16-2,BA17,BA17a,BA17b,BA17c,BA17d,BA17d1,BA17d2,BA17e,BA18(舊),BA18,BA19,BA20(舊),BA20,BA21,BA22,BA23,BA24,CA01,CA02,CA03,CA04,CA05,CA06,CA07,CA08,CB01,CB01a,CB02,CB03,CB04,CC01,CD01,CD02,GA01,GA02,GA09,DA01,SC09,服務未遇處理費,RA03,RA07".split(",")


def performance_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    """Create the six-sheet employee-performance workbook used by Luna."""
    query = (report_query(ServiceRecord, filters).join(Client).join(Employee).join(ServiceItem)
             .filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end))
    if filters.get("supervisor"):
        query = query.filter(Client.main_supervisor == filters["supervisor"])
    records = query.order_by(ServiceRecord.service_date, ServiceRecord.id).all()
    org = setting_value("organization", "name", "")
    label = f"{job.year_month.replace('-', '年')}月"
    def blank(size=87): return [""] * size
    def amount(record): return (record.quantity or 0) * (record.service_item.price or 0) if record.service_item else 0
    def code_index(code):
        try: return PERFORMANCE_CODES.index(code)
        except ValueError: return None
    groups = {e.id: [r for r in records if r.employee_id == e.id] for e in report_query(Employee, filters).order_by(Employee.code).all()}
    def staff_row(employee, own, start_col=0, include_id=True):
        row = blank(); row[0] = employee.code; row[1] = employee.name; row[2] = employee.profile.id_no if employee.profile else ""; row[3] = employee.code; row[4] = employee.supervisor
        row[5] = sum(amount(r) for r in own)
        for r in own:
            idx = code_index(r.service_item.code if r.service_item else "")
            if idx is not None: row[6 + idx] = (row[6 + idx] or 0) + (r.quantity or 0)
        return row
    def filtered(own, self_pay):
        return [r for r in own if ((r.service_item.item_type == "自費") == self_pay)]
    employees = report_query(Employee, filters).order_by(Employee.code).all()
    all_rows = [staff_row(e, groups[e.id]) for e in employees]
    self_rows = [staff_row(e, filtered(groups[e.id], True)) for e in employees]
    subsidy_rows = [staff_row(e, filtered(groups[e.id], False)) for e in employees]
    def item_rows(own_type):
        prices = blank(); prices[0] = ""; prices[5] = ""
        for r in records:
            if ((r.service_item.item_type == "自費") != own_type): continue
            idx = code_index(r.service_item.code if r.service_item else "")
            if idx is not None: prices[6 + idx] = r.service_item.price or 0
        rows = [prices]
        return rows + ([staff_row(e, filtered(groups[e.id], own_type)) for e in employees])
    summary_rows = []
    for title, own_type in [("自費項目", True), ("自費項目(離島)", None), ("補助項目", False), ("補助項目(離島)", None)]:
        own = records if own_type is None else [r for r in records if ((r.service_item.item_type == "自費") == own_type)]
        sr = blank(); sr[0] = title; sr[4] = sum(amount(r) for r in own)
        for r in own:
            idx = code_index(r.service_item.code if r.service_item else "")
            if idx is not None: sr[5 + idx] = (sr[5 + idx] or 0) + (r.quantity or 0)
        summary_rows.append(sr)
    total = blank(); total[0] = "合計"; total[4] = sum(amount(r) for r in records)
    for r in records:
        idx = code_index(r.service_item.code if r.service_item else "")
        if idx is not None: total[5 + idx] = (total[5 + idx] or 0) + (r.quantity or 0)
    summary_rows.append(total)
    # The amount and group labels live on row 2; row 3 keeps column 6 blank
    # and starts the service-code columns at column 7 (87 columns total).
    base_headers = ["編號", "照服員姓名", "身分證字號", "帳號", "主責督導", ""] + PERFORMANCE_CODES
    # Luna keeps the same 87 columns on every sheet; the sixth row is a
    # price row for item sheets and blank on staff/summary sheets.
    title = f"{org}     {label}     居服員績效表"
    stat = [[title], ["統計項目", "", "", "", "申請金額", "補助項目(次數)"], ["", "", "", "", "", *PERFORMANCE_CODES], *summary_rows]
    staff = [[title], ["基本資料", "", "", "", "申請金額", "照顧項目(次數)"], base_headers, *all_rows]
    self_sheet = [[title], ["基本資料", "", "", "", "申請金額", "照顧項目(次數)"], base_headers, *item_rows(True)]
    self_island = [[title], ["基本資料", "", "", "", "申請金額", "照顧項目(次數)"], base_headers, *item_rows(None)]
    subsidy = [[title], ["基本資料", "", "", "", "申請金額", "照顧項目(次數)"], base_headers, *item_rows(False)]
    subsidy_island = [[title], ["基本資料", "", "", "", "申請金額", "照顧項目(次數)"], base_headers, *item_rows(None)]
    return xlsx_bytes_from_tables([("績效統計", stat), ("員工績效表", staff), ("自費項目", self_sheet), ("自費項目 (離島)", self_island), ("補助項目", subsidy), ("補助項目 (離島)", subsidy_island)])


def planned_report_rows(filters,start,end):
    """Expand a multi-item shift without counting its primary item twice."""
    from types import SimpleNamespace
    query = report_query(Schedule,{k:v for k,v in filters.items() if k not in ("codes","funding")})
    rows = []
    for shift in query.filter(Schedule.service_date>=start,Schedule.service_date<end).order_by(Schedule.service_date,Schedule.start_time,Schedule.id):
        for part in shift.service_items or [shift]:
            item = part.service_item
            if filters.get("codes") and item.code[:1] not in filters["codes"]:
                continue
            if filters.get("funding") and (filters["funding"]=="自費") != (item.item_type=="自費"):
                continue
            begin,finish = part.start_time or shift.start_time,part.end_time or shift.end_time
            minutes = (datetime.combine(start,finish)-datetime.combine(start,begin)).seconds//60
            rows.append(SimpleNamespace(client=shift.client,client_id=shift.client_id,employee=shift.employee,
                employee_id=shift.employee_id,service_item=item,quantity=part.quantity,service_date=shift.service_date,
                checkin_time=begin,checkout_time=finish,minutes=getattr(part,"minutes",minutes),
                notes=shift.notes,schedule=shift))
    return rows


def client_fee_zip_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    """Create the standard fee ZIP: one 9-column fee sheet per client."""
    query = (report_query(ServiceRecord, filters).join(Client).join(Employee).join(ServiceItem)
             .filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end))
    if filters.get("supervisor"):
        query = query.filter(Client.main_supervisor == filters["supervisor"])
    records = query.order_by(Client.main_supervisor, Client.name, ServiceRecord.service_date, ServiceRecord.id).all()
    if filters.get("planned"):
        records = planned_report_rows(filters,month_start,month_end)
    groups = {}
    for record in records:
        key = (record.client_id,record.employee_id if filters.get("per_worker") else None)
        groups.setdefault(key,[]).append(record)
    summary = [["案號","姓名","服務員","服務金額","政府補助","民眾繳納"]]
    organization = setting_value("organization", "name", "") or ((Institution.query.first().name if Institution.query.first() else ""))
    receipt = job.report_type.startswith("個案收據")
    simple = job.report_type.startswith("個案收據簡版")
    label_text = job.report_type if receipt else "居家服務收費單"
    period_text = f"{month_start:%Y/%m/%d} ～ {month_end-timedelta(days=1):%Y/%m/%d}"
    sheets: list[tuple[str, list[list[object]]]] = []
    for own in groups.values():
        client = own[0].client
        worker = own[0].employee if filters.get("per_worker") else None
        worker_label = worker.name if worker and filters.get("show_worker",True) else ""
        profile = getattr(client, "profile", None)
        welfare = (getattr(profile, "welfare_type", "") if profile else "") or "第三類"
        ratio = 0.05 if "第二" in welfare else 0.16
        cms = client.cms_level or ""
        sheet_rows: list[list[object]] = [
            [organization],
            [f"{period_text}     {label_text}"],
            ["個案姓名", client.name, "福利身分", "", "", f"{welfare}（部分負擔比率{int(ratio * 100)}%）"],
            ["身分證字號", client.id_no if filters.get("show_id") else (client.id_no[:6] + "****") if client.id_no else "", "CMS(失能)", "", "", cms],
            ["類型", "服務項目", "日期", "", "時段", "", "時數 / (分鐘)", "次數", "服務員"],
            ["", "", "", "", "", "", "", "", ""],
        ]
        grouped: dict[tuple[str, str], list[ServiceRecord]] = {}
        for record in own:
            item = record.service_item
            key = (item.code if item else "", item.name if item else "")
            grouped.setdefault(key, []).append(record)
            schedule = record.schedule
            start = schedule.start_time if schedule and not receipt else record.checkin_time
            end = schedule.end_time if schedule and not receipt else record.checkout_time
            item_type = "自費" if item and item.item_type == "自費" else "補助"
            time_range = f"{start.strftime('%H:%M') if start else ''} ~ {end.strftime('%H:%M') if end else ''}"
            sheet_rows.append([item_type, f"{key[0]} {key[1]}".strip(), record.service_date, "", time_range, "", record.minutes or 0, record.quantity or 0, record.employee.name if record.employee and filters.get("show_worker",True) else ""])
        if simple:
            sheet_rows = sheet_rows[:4]
        sheet_rows.append(["類型", "服務項目", "次數", "單價", "總價", "部分 / 負擔", "小計", "", ""])
        gross = burden_total = 0
        for (code, name), item_records in grouped.items():
            item = item_records[0].service_item
            quantity = sum(record.quantity or 0 for record in item_records)
            unit_price = item.price if item else 0
            total = quantity * unit_price
            gross += total
            burden = 0 if item and item.item_type == "自費" else int(total * ratio)
            subtotal = burden if item and item.item_type != "自費" else total
            burden_total += subtotal
            label = f"{code} {name}".strip()
            sheet_rows.append(["自費" if item and item.item_type == "自費" else "補助", label, quantity, unit_price, total, burden, subtotal, "", ""])
        if "charge_types" in filters and ("paid" if burden_total else "free") not in filters["charge_types"]:
            continue
        summary.append([client.case_no,client.name,worker_label,gross,gross-burden_total,burden_total])
        if filters.get("subsidy_total"):
            sheet_rows.append(["政府補助總計","","","","",gross-burden_total])
        if filters.get("gross_total"):
            sheet_rows.append(["補助+自付的費用總計","","","","",gross])
        sheet_rows.append(["民眾繳納 合計", "", "", "", "", burden_total, "", "", ""])
        dates = sorted({record.service_date for record in own})
        quantities = [sum(record.quantity or 0 for record in own if record.service_date == day) for day in dates]
        sheet_rows.extend([
            [f"服務日期 : {', '.join(day.strftime('%m/%d') for day in dates)}", "", "個案或家屬簽章:"],
            [f"服務次數 : {', '.join(f'{value:02d}' for value in quantities)}", ""],
            [f"銀行名稱 : ", ""],
            ["服務機構電話 : ", ""],
            ["備註 : 暫無", ""],
        ])
        sheet_name = f"{client.main_supervisor or '未分派'}_{client.name}-{welfare}"[:31]
        if worker:
            sheet_name = f"{len(sheets)+1}_{worker_label}_{client.name}"[:31]
        sheets.append((sheet_name, sheet_rows))
    if not sheets:
        sheets = [("尚無資料", [[organization], [f"{period_text}     {label_text}"], ["本期間沒有服務紀錄"]])]
    if filters.get("receipt_summary"):
        sheets.insert(0,("收據總表",[[organization],[period_text],*summary]))
    archive = io.BytesIO()
    stem = Path(report_filename(job,filters)).stem
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for offset in range(0, len(sheets), 50):
            bundle.writestr(f"{stem}({offset // 50}).xlsx", xlsx_bytes_from_tables(sheets[offset:offset + 50]))
    return archive.getvalue()


def supervision_performance_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    """Create Luna's five-sheet 督導績效表 workbook."""
    query = (report_query(ServiceRecord, filters).join(Client).join(Employee).join(ServiceItem)
             .filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end))
    records = query.order_by(ServiceRecord.service_date, ServiceRecord.id).all()
    schedules = (report_query(Schedule, filters).join(Client).join(Employee).join(ServiceItem)
                 .filter(Schedule.service_date >= month_start, Schedule.service_date < month_end).all())
    visits = (report_query(VisitRecord, filters).join(Client).outerjoin(Employee)
              .filter(VisitRecord.filled_on >= month_start, VisitRecord.filled_on < month_end).all())
    organization = setting_value("organization", "name", "") or ((Institution.query.first().name if Institution.query.first() else ""))
    label = f"{job.year_month.replace('-', '年')}月"
    categories = ["B", "C", "G", "A", "D", "S", "O"]

    def bucket(code: str) -> int | None:
        code = (code or "").upper()
        for index, prefix in enumerate(categories):
            if code.startswith(prefix): return index
        return None

    def amount(record: ServiceRecord) -> float:
        return (record.quantity or 0) * (record.service_item.price or 0) if record.service_item else 0

    def account(name: str) -> str:
        if not name: return ""
        user = User.query.filter_by(name=name).first()
        return user.username if user else ""

    def blank(size: int) -> list[object]: return [""] * size

    def row_values(base: list[object], values: list[float]) -> list[object]:
        row = base + [0] * 7
        for index, value in enumerate(values[:7]): row[len(base) + index] = round(value, 2)
        return row

    supervisor_names = sorted({client.main_supervisor for client in report_query(Client, filters).all() if client.main_supervisor} | {employee.name for employee in report_query(Employee, filters).filter(Employee.role.contains("督導")).all()})
    records_by_supervisor: dict[str, list[ServiceRecord]] = {name: [] for name in supervisor_names}
    for record in records:
        supervisor = record.employee.supervisor if record.employee else ""
        if supervisor: records_by_supervisor.setdefault(supervisor, []).append(record)
    supervisor_rows: list[list[object]] = []
    for index, name in enumerate(supervisor_names, 1):
        own = records_by_supervisor.get(name, [])
        employee_ids = {record.employee_id for record in own}
        client_ids = {record.client_id for record in own}
        # Include assigned employees/clients even when the selected month has no service.
        employee_ids.update(employee.id for employee in report_query(Employee, filters).filter_by(supervisor=name).all())
        client_ids.update(client.id for client in report_query(Client, filters).filter_by(main_supervisor=name).all())
        employee_amounts = [sum(amount(record) for record in own if bucket(record.service_item.code if record.service_item else "") == category) for category in range(7)]
        client_amounts = [sum(amount(record) for record in own if bucket(record.service_item.code if record.service_item else "") == category) for category in range(7)]
        visit_rows = [visit for visit in visits if (visit.employee and visit.employee.name == name) or (not visit.employee and visit.client and visit.client.main_supervisor == name)]
        location_counts = {"本機構": 0, "案家": 0, "醫院": 0, "其他": 0}
        phone_count = 0
        home_count = 0
        for visit in visit_rows:
            location = visit.location or "其他"
            key = "本機構" if "機構" in location else "案家" if "案家" in location else "醫院" if "醫院" in location else "其他"
            location_counts[key] += 1
            phone_count += 1 if "電訪" in (visit.visit_type or "") else 0
            home_count += 1 if "家訪" in (visit.visit_type or "") else 0
        supervisor_rows.append([index, name, account(name), len(employee_ids), round(sum(record.minutes or 0 for record in own) / 60, 2), *employee_amounts, len(client_ids), *client_amounts, round(sum(record.minutes or 0 for record in own) / 60, 2), location_counts["本機構"], location_counts["案家"], location_counts["醫院"], location_counts["其他"], phone_count, home_count])
    stat_headers = ["編號", "督導員姓名", "督導員帳號", "當月管理照服員數", "服務累積時數", "申請金額(B碼)", "申請金額(C碼)", "申請金額(G碼)", "申請金額(A碼)", "申請金額(D碼)", "申請金額(S碼)", "申請金額(O碼)", "管理個案數", "申請金額(B碼)", "申請金額(C碼)", "申請金額(G碼)", "申請金額(A碼)", "申請金額(D碼)", "申請金額(S碼)", "申請金額(O碼)", "服務時數", "本機構", "案家", "醫院", "其他", "電訪次數", "家訪次數"]
    stat_sheet = [[f"{organization} {label} 督導績效表"], ["基本資料", "", "", "照服員統計項目", "", "", "", "", "", "", "", "", "個案統計項目", "", "", "", "", "", "", "", "服務時數", "督導訪視紀錄表", "", "", "", "訪視方式"], stat_headers, *supervisor_rows]

    employee_headers = ["編號", "督導員姓名", "督導員帳號", "照服員姓名", "照服員帳號", "申請金額(B碼)", "申請金額(C碼)", "申請金額(G碼)", "申請金額(A碼)", "申請金額(D碼)", "申請金額(S碼)", "申請金額(O碼)", "排班時數", "排班加班時數", "排班次數", "未到班次數", "未簽退次數", "遲到次數", "時數不足次數", "補登次數", "二維條碼異常次數"]
    employee_rows = []
    for index, employee in enumerate(report_query(Employee, filters).order_by(Employee.supervisor, Employee.code).all(), 1):
        own = [record for record in records if record.employee_id == employee.id]
        assigned = [schedule for schedule in schedules if schedule.employee_id == employee.id]
        amounts = [sum(amount(record) for record in own if bucket(record.service_item.code if record.service_item else "") == category) for category in range(7)]
        scheduled_minutes = sum((schedule.quantity or 0) * (schedule.service_item.unit_minutes if schedule.service_item else 0) for schedule in assigned)
        overtime_minutes = sum((schedule.quantity or 0) * (schedule.service_item.unit_minutes if schedule.service_item else 0) for schedule in assigned if schedule.overtime_type and schedule.overtime_type != "平日")
        employee_rows.append([index, employee.supervisor, account(employee.supervisor), employee.name, employee.code, *amounts, round(scheduled_minutes / 60, 2), round(overtime_minutes / 60, 2), len(assigned), 0, sum(1 for record in own if record.status != "已簽退"), 0, sum(1 for record in own if (record.minutes or 0) < 30), len(own), 0])
    employee_sheet = [[f"{organization} {label} 督導績效表"], ["基本資料", "", "", "", "", "服務狀況"], employee_headers, *employee_rows]

    client_headers = ["編號", "督導員姓名", "督導員帳號", "個案姓名", "個案案號", "個案身分證字號", "申請金額(B碼)", "申請金額(C碼)", "申請金額(G碼)", "申請金額(A碼)", "申請金額(D碼)", "申請金額(S碼)", "申請金額(O碼)", "服務時數"]
    client_rows = []
    for index, client in enumerate(report_query(Client, filters).order_by(Client.main_supervisor, Client.case_no).all(), 1):
        own = [record for record in records if record.client_id == client.id]
        amounts = [sum(amount(record) for record in own if bucket(record.service_item.code if record.service_item else "") == category) for category in range(7)]
        client_rows.append([index, client.main_supervisor, account(client.main_supervisor), client.name, client.case_no, client.id_no, *amounts, round(sum(record.minutes or 0 for record in own) / 60, 2)])
    client_sheet = [[f"{organization} {label} 督導績效表"], ["基本資料", "", "", "", "", "", "服務狀況"], client_headers, *client_rows]

    visit_headers = ["編號", "填表員", "督導員帳號", "個案姓名", "個案案號", "個案身分證字號", "本機構", "案家", "醫院", "其他", "電訪次數", "家訪次數"]
    visit_rows = []
    for index, visit in enumerate(visits, 1):
        location = visit.location or "其他"
        visit_rows.append([index, visit.employee.name if visit.employee else visit.reviewer, account(visit.employee.name if visit.employee else visit.reviewer), visit.client.name, visit.client.case_no, visit.client.id_no, 1 if "機構" in location else 0, 1 if "案家" in location else 0, 1 if "醫院" in location else 0, 0 if any(token in location for token in ("機構", "案家", "醫院")) else 1, 1 if "電訪" in (visit.visit_type or "") else 0, 1 if "家訪" in (visit.visit_type or "") else 0])
    visit_sheet = [[f"{organization} {label} 督導績效表"], ["基本資料", "", "", "", "", "", "督導訪視紀錄表", "", "", "", "訪視方式"], visit_headers, *visit_rows]
    notes = [["督導績效表 訪視紀錄統計說明"], ["1. 「督導訪視紀錄」相關欄位（訪視方式、家訪次數、電訪次數）是依表單「填表日期」落在當月份統計。"], ["2. 訪視紀錄歸屬於「填表人（建立者）」，不是表單上的簽名督導。"], ["3. 一筆紀錄的訪視方式若同時勾選家訪與電訪，兩項各計 1 次。"], ["4. 個案、客戶、員工或帳號任一已失效的紀錄不會計入。"]]
    return xlsx_bytes_from_tables([("績效統計", stat_sheet), ("督導績效表 (員工)", employee_sheet), ("督導績效表 (個案)", client_sheet), ("督導訪視紀錄表(個案)", visit_sheet), ("說明", notes)])


def disability_outcome_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    """身心障礙者居家照顧服務成果（單一 XLSX）。"""
    query = report_query(Client, filters)
    if filters.get("supervisor"):
        query = query.filter(Client.main_supervisor == filters["supervisor"])
    clients = query.order_by(Client.case_no).all()
    records = report_query(ServiceRecord, filters).filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end).order_by(ServiceRecord.service_date, ServiceRecord.id).all()
    by_client: dict[int, list[ServiceRecord]] = {}
    for record in records:
        by_client.setdefault(record.client_id, []).append(record)
    headers = ["編號", "案號", "姓名", "身分證字號", "性別", "出生年月日", "年齡", "身心障礙類別", "CMS等級", "服務月份", "服務天數", "服務人次", "服務時數", "補助金額", "民眾負擔", "備註"]
    rows: list[list[object]] = []
    for index, client in enumerate(clients, 1):
        own = by_client.get(client.id, [])
        profile = getattr(client, "profile", None)
        birth = getattr(profile, "birth_date", None) if profile else None
        days = len({r.service_date for r in own})
        visits = sum(r.quantity or 0 for r in own)
        minutes = sum(r.minutes or 0 for r in own)
        subsidy = sum((r.quantity or 0) * (r.service_item.price or 0) for r in own if r.service_item and r.service_item.item_type != "自費")
        burden = sum((r.quantity or 0) * (r.service_item.price or 0) for r in own if r.service_item and r.service_item.item_type == "自費")
        rows.append([index, client.case_no, client.name, client.id_no, client.gender, _report_date(birth), _report_age(birth), client.disability, client.cms_level, job.year_month, days, visits, round(minutes / 60, 2), subsidy, burden, client.notes])
    title = f"{job.year_month.replace('-', '年')}月 身心障礙者居家照顧服務成果"
    return xlsx_bytes_from_tables([("身心障礙者居家照顧服務成果", [[title], ["服務成果", "", "", "", "", "", "", "", "", "", "", "", "", ""], headers, *rows])])


def split_service_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date, a_code_equal: bool = False) -> bytes:
    """居服員拆帳表；A碼均分版將同月 A 碼依員工筆數均分。"""
    query = (report_query(ServiceRecord, filters).join(Client).join(Employee).join(ServiceItem)
             .filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end))
    if filters.get("supervisor"):
        query = query.filter(Client.main_supervisor == filters["supervisor"])
    records = query.order_by(Employee.code, ServiceRecord.service_date, ServiceRecord.id).all()
    if filters.get("planned"):
        records = [r for r in planned_report_rows(filters,month_start,month_end) if not r.service_item.code.startswith("A")]
    headers = ["編號", "居服員編號", "居服員姓名", "案號", "個案姓名", "服務日期", "服務項目代碼", "服務項目", "服務類別", "數量", "分鐘", "單價", "服務金額", "A碼金額", "拆帳比例", "拆帳金額", "備註"]
    employee_count: dict[int, int] = {}
    for record in records:
        employee_count[record.employee_id] = employee_count.get(record.employee_id, 0) + 1
    rows: list[list[object]] = []
    for index, record in enumerate(records, 1):
        quantity = record.quantity or 0
        price = record.service_item.price if record.service_item else 0
        amount = quantity * price
        is_a = bool(record.service_item and (record.service_item.item_type or "").upper().startswith("A"))
        a_amount = amount if is_a else 0
        share = (1 / employee_count.get(record.employee_id, 1)) if (a_code_equal and is_a) else 1
        rows.append([index, record.employee.code if record.employee else "", record.employee.name if record.employee else "", record.client.case_no, record.client.name, _report_date(record.service_date), record.service_item.code if record.service_item else "", record.service_item.name if record.service_item else "", record.service_item.item_type if record.service_item else "", quantity, record.minutes or 0, price, amount, a_amount, share, round(amount * share, 2), record.notes])
    title = f"{job.year_month.replace('-', '年')}月 {'居服員拆帳表(A碼均分)' if a_code_equal else '居服員拆帳表'}"
    sheet = "居服員拆帳表(A碼均分)" if a_code_equal else "居服員拆帳表"
    tables = [(sheet, [[title], ["拆帳明細"], headers, *rows])]
    if filters.get("worker_details"):
        details = {}
        for row in rows:
            details.setdefault(row[1],[]).append(row)
        for index,(code,group) in enumerate(details.items(),1):
            tables.append((f"{index}_{code}",[[title],[group[0][2]],headers,*group]))
    return xlsx_bytes_from_tables(tables)


def employee_attendance_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    """員工出勤表，包含每日打卡、加班與請假欄位。"""
    query = report_query(Attendance, filters).join(Employee).filter(Attendance.work_date >= month_start, Attendance.work_date < month_end)
    if filters.get("supervisor"):
        query = query.filter(Employee.supervisor == filters["supervisor"])
    headers = ["編號", "員工編號", "員工姓名", "角色", "日期", "上班打卡", "下班打卡", "加班開始", "加班結束", "出勤時數", "加班時數", "請假", "備註"]
    rows = []
    for index, item in enumerate(query.order_by(Attendance.work_date, Employee.code).all(), 1):
        fmt = lambda value: value.strftime("%H:%M") if value else ""
        hours = lambda start, end: round((datetime.combine(date.today(), end) - datetime.combine(date.today(), start)).total_seconds() / 3600, 2) if start and end else 0
        rows.append([index, item.employee.code, item.employee.name, item.employee.role, _report_date(item.work_date), fmt(item.clock_in), fmt(item.clock_out), fmt(item.overtime_start), fmt(item.overtime_end), hours(item.clock_in, item.clock_out), hours(item.overtime_start, item.overtime_end), "是" if item.has_leave else "否", item.notes])
    title = f"{job.year_month.replace('-', '年')}月 員工出勤表"
    tables = [("員工出勤表",[[title],["出勤明細"],headers,*rows])]
    if filters.get("schedule_only") or filters.get("case_numbers") or filters.get("hour_stats"):
        planned = planned_report_rows(filters,month_start,month_end)
        case = bool(filters.get("case_numbers"))
        names = ["員工編號","姓名","日期","開始","結束","服務碼","分鐘"] + (["案號"] if case else [])
        lines = [[r.employee.code,r.employee.name,_report_date(r.service_date),r.checkin_time.strftime("%H:%M"),
                  r.checkout_time.strftime("%H:%M"),r.service_item.code,r.minutes]+([r.client.case_no] if case else []) for r in planned]
        if filters.get("schedule_only"):
            tables = []
        if case or filters.get("schedule_only"):
            tables.append(("排班時間",[[title],["預排班"],names,*lines]))
        if filters.get("hour_stats"):
            totals = {}
            for r in planned:
                key = (r.employee.code,r.employee.name,r.service_item.code)
                totals[key] = totals.get(key,0) + r.minutes
            tables.append(("服務項目時數統計",[[title],["預排班"],["員工編號","姓名","服務碼","時數"],
                           *[[*key,round(value/60,2)] for key,value in totals.items()]]))
    return xlsx_bytes_from_tables(tables)


def employee_summary_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    """員工總表：基本資料與當月服務、班表、出勤統計。"""
    employees = report_query(Employee, filters).order_by(Employee.code).all()
    records = report_query(ServiceRecord, filters).filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end).all()
    schedules = report_query(Schedule, filters).filter(Schedule.service_date >= month_start, Schedule.service_date < month_end).all()
    attendances = report_query(Attendance, filters).filter(Attendance.work_date >= month_start, Attendance.work_date < month_end).all()
    leaves = report_query(LeaveRecord, filters).filter(LeaveRecord.start_date < month_end, LeaveRecord.end_date >= month_start).all()
    def grouped(rows):
        result = {employee.id: [] for employee in employees}
        for row in rows:
            result.setdefault(row.employee_id, []).append(row)
        return result
    rec_map, sch_map, att_map, leave_map = grouped(records), grouped(schedules), grouped(attendances), grouped(leaves)
    headers = ["編號", "員工編號", "姓名", "性別", "角色", "類別", "督導", "到職日", "薪資類型", "時薪", "月薪", "狀態", "電話", "地址", "當月服務筆數", "當月服務時數", "當月班表筆數", "當月出勤天數", "當月請假筆數", "備註"]
    rows = []
    for index, employee in enumerate(employees, 1):
        own_records = rec_map[employee.id]
        rows.append([index, employee.code, employee.name, employee.gender, employee.role, employee.category, employee.supervisor, _report_date(employee.hire_date), employee.salary_type, employee.hourly_rate, employee.monthly_salary, employee.status, employee.phone, employee.address, len(own_records), round(sum(r.minutes or 0 for r in own_records) / 60, 2), len(sch_map[employee.id]), len(att_map[employee.id]), len(leave_map[employee.id]), employee.notes])
    title = f"{job.year_month.replace('-', '年')}月 員工總表"
    return xlsx_bytes_from_tables([("員工總表", [[title], ["員工基本資料及統計", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", ""], headers, *rows])
    ])


def schedule_over_limit_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    """排班超過核定數量表：依個案及服務項目列出核定額度與排班差異。"""
    schedules = (report_query(Schedule, filters).join(Client).join(Employee).join(ServiceItem)
                 .filter(Schedule.service_date >= month_start, Schedule.service_date < month_end)
                 .order_by(Client.case_no, ServiceItem.code, Schedule.service_date, Schedule.id).all())
    if filters.get("supervisor"):
        schedules = [row for row in schedules if row.client.main_supervisor == filters["supervisor"]]
    grouped = {}
    for schedule in schedules:
        for part in schedule.service_items or [schedule]:
            key = (schedule.client_id, part.service_item_id)
            grouped[key] = grouped.get(key,0) + part.quantity
    headers = ["編號","案號","個案姓名","督導","服務項目代碼","服務項目","核定數量","排班數量","超出數量","服務月份","備註"]
    rows = []
    limits = {}
    for (client_id,item_id),planned in grouped.items():
        client = db.session.get(Client,client_id)
        item = db.session.get(ServiceItem,item_id)
        if client_id not in limits:
            plans = CarePlan.query.filter(CarePlan.client_id==client_id,CarePlan.effective_from<month_end,
                db.or_(CarePlan.effective_to.is_(None),CarePlan.effective_to>=month_start))
            if filters.get("plan_mode")=="best":
                plans = plans.order_by(CarePlan.approved_amount.desc())
            plan = plans.order_by(CarePlan.effective_from.desc(),CarePlan.id.desc()).first()
            quantities = {}
            if plan:
                for code,qty in re.findall(r"(?m)^- (\S+) [^\n]*?：([0-9]+(?:\.[0-9]+)?)",plan.content or ""):
                    quantities[code] = quantities.get(code,0) + float(qty)
            limits[client_id] = quantities
        approved = limits[client_id].get(item.code)
        if approved is not None and planned<=approved:
            continue
        rows.append([len(rows)+1,client.case_no,client.name,client.main_supervisor,item.code,item.name,
                     approved if approved is not None else "",planned,planned-approved if approved is not None else "",
                     job.year_month,"超量" if approved is not None else "未提供逐項核定數量"])
    title = f"{job.year_month.replace('-', '年')}月 排班超過核定數量表"
    return xlsx_bytes_from_tables([("排班超過核定數量表", [[title], ["排班與核定額度差異", "", "", "", "", "", "", "", "", "", ""], headers, *rows])])


def receipt_zip_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date, simplified: bool = False) -> bytes:
    """個案收據與簡版均以 ZIP 內含個案 XLSX，沿用收費單的逐案分檔規則。"""
    raw = client_fee_zip_bytes(job, filters, month_start, month_end)
    return raw


def care_management_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    """護聯系統月報／區間報表的可上傳 XLSX。"""
    query = (report_query(ServiceRecord, filters).join(Client).join(Employee).join(ServiceItem)
             .filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end)
             .order_by(ServiceRecord.service_date, ServiceRecord.id))
    records = query.all()
    headers = ["序號", "身分證字號", "個案姓名", "案號", "服務日期", "服務項目代碼", "服務項目名稱", "服務類別", "數量", "服務分鐘", "服務員身分證", "服務員姓名", "督導", "單價", "服務金額", "上班時間", "下班時間", "服務狀態", "備註"]
    rows = []
    for index, record in enumerate(records, 1):
        rows.append([index, record.client.id_no, record.client.name, record.client.case_no, _report_date(record.service_date), record.service_item.code if record.service_item else "", record.service_item.name if record.service_item else "", record.service_item.item_type if record.service_item else "", record.quantity or 0, record.minutes or 0, getattr(record.employee.profile, "id_no", "") if record.employee and record.employee.profile else "", record.employee.name if record.employee else "", record.client.main_supervisor, record.service_item.price if record.service_item else 0, (record.quantity or 0) * (record.service_item.price or 0) if record.service_item else 0, record.checkin_time.strftime("%H:%M") if record.checkin_time else "", record.checkout_time.strftime("%H:%M") if record.checkout_time else "", record.status, record.notes])
    title = f"{job.year_month.replace('-', '年')}月 護聯統計表"
    return xlsx_bytes_from_tables([("護聯統計表", [[title], ["服務明細", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", ""], headers, *rows])])


def body_measurement_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    """生理量測總表，依仁寶預設以個案分頁。"""
    query = report_query(HealthRecord, filters).filter(HealthRecord.recorded_on >= month_start, HealthRecord.recorded_on < month_end,
        HealthRecord.client_id.isnot(None), ~HealthRecord.record_type.in_(["covid","flu","pcv","footprint"]))
    records = query.order_by(HealthRecord.client_id, HealthRecord.recorded_on, HealthRecord.id).all()
    headers = ["日期", "個案案號", "個案姓名", "量測項目", "數值", "單位/品牌", "填寫人", "備註"]
    rows = []
    by_client: dict[int | None, list[HealthRecord]] = {}
    for record in records:
        by_client.setdefault(record.client_id, []).append(record)
    for record in records:
        rows.append([_report_date(record.recorded_on), record.client.case_no if record.client else "", record.client.name if record.client else "", record.record_type, record.value, record.brand, record.employee.name if record.employee else "", record.notes])
    sheets: list[tuple[str, list[list[object]]]] = [("生理量測總表", [[f"{month_start.strftime('%Y年%m月%d日')}_至_{(month_end - timedelta(days=1)).strftime('%Y年%m月%d日')} 生理量測總表"], headers, *rows])]
    for client_id, own in by_client.items():
        client = own[0].client if own else None
        if not client:
            continue
        sheet_rows = [[_report_date(r.recorded_on), r.record_type, r.value, r.brand, r.employee.name if r.employee else "", r.notes] for r in own]
        sheets.append(((client.case_no or client.name)[:31], [[f"{client.case_no} {client.name} 生理量測"], ["日期", "量測項目", "數值", "單位/品牌", "填寫人", "備註"], *sheet_rows]))
    return xlsx_bytes_from_tables(sheets)


def ten_year_plan_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    """長期照顧十年計畫（居家服務）年度彙總。"""
    year_start = month_start.replace(month=1, day=1)
    year_end = year_start.replace(year=year_start.year + 1)
    records = (report_query(ServiceRecord, filters).join(Client).join(ServiceItem)
               .filter(ServiceRecord.service_date >= year_start, ServiceRecord.service_date < year_end)
               .order_by(Client.case_no, ServiceRecord.service_date).all())
    grouped: dict[int, list[ServiceRecord]] = {}
    for record in records:
        grouped.setdefault(record.client_id, []).append(record)
    headers = ["編號", "案號", "個案姓名", "身分證字號", "CMS等級", "服務起日", "年度服務天數", "年度服務人次", "年度服務時數", "補助金額", "民眾負擔", "服務項目", "主責督導"]
    rows = []
    for index, client in enumerate(report_query(Client, filters).order_by(Client.case_no).all(), 1):
        own = grouped.get(client.id, [])
        amount = sum((r.quantity or 0) * (r.service_item.price or 0) for r in own if r.service_item)
        rows.append([index, client.case_no, client.name, client.id_no, client.cms_level, _report_date(client.service_start), len({r.service_date for r in own}), sum(r.quantity or 0 for r in own), round(sum(r.minutes or 0 for r in own) / 60, 2), amount, 0, ", ".join(sorted({r.service_item.code for r in own if r.service_item})), client.main_supervisor])
    title = f"{year_start.year}年全年 長期照顧十年計畫(居家服務)"
    return xlsx_bytes_from_tables([("長期照顧十年計畫", [[title], headers, *rows])])


def employee_temperature_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    records = (report_query(HealthRecord, filters).filter(HealthRecord.employee_id.isnot(None), HealthRecord.record_type.in_(["temperature", "體溫"]), HealthRecord.recorded_on >= month_start, HealthRecord.recorded_on < month_end)
               .order_by(HealthRecord.recorded_on, HealthRecord.employee_id, HealthRecord.id).all())
    headers = ["編號", "日期", "員工編號", "員工姓名", "體溫", "狀態", "備註"]
    rows = [[index, _report_date(r.recorded_on), r.employee.code if r.employee else "", r.employee.name if r.employee else "", r.value, r.status, r.notes] for index, r in enumerate(records, 1)]
    title = f"{month_start.strftime('%Y年%m月%d日')}_至_{(month_end - timedelta(days=1)).strftime('%Y年%m月%d日')}_員工體溫統計表"
    return xlsx_bytes_from_tables([("員工體溫統計表", [[title], headers, *rows])])


def supervisor_visit_summary_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    query = report_query(VisitRecord, filters).join(Client).filter(VisitRecord.visit_on >= month_start, VisitRecord.visit_on < month_end)
    if filters.get("supervisor"):
        query = query.filter(Client.main_supervisor == filters["supervisor"])
    visits = query.order_by(VisitRecord.visit_on, VisitRecord.id).all()
    headers = ["編號", "訪視日期", "填表日期", "督導/訪視人員", "案號", "個案姓名", "訪視類型", "地點", "訪視對象", "訪視內容", "追蹤事項", "核閱狀態"]
    rows = [[index, _report_date(v.visit_on), _report_date(v.filled_on), v.employee.name if v.employee else v.reviewer, v.client.case_no, v.client.name, v.visit_type, v.location, v.subject, v.content, v.follow_up, "已核閱" if v.reviewed else "未核閱"] for index, v in enumerate(visits, 1)]
    title = f"{month_start.strftime('%Y年%m月%d日')}_至_{(month_end - timedelta(days=1)).strftime('%Y年%m月%d日')}_督導訪視紀錄總表"
    return xlsx_bytes_from_tables([("督導訪視紀錄總表", [[title], headers, *rows])])


def b_code_form_zip_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    """高雄市 B 碼紀錄表單 ZIP，依個案輸出工作簿。"""
    records = (report_query(ServiceRecord, filters).join(Client).join(Employee).join(ServiceItem)
               .filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end)
               .order_by(Client.case_no, ServiceRecord.service_date, ServiceRecord.id).all())
    if filters.get("supervisor"):
        records = [r for r in records if r.client.main_supervisor == filters["supervisor"]]
    grouped: dict[int, list[ServiceRecord]] = {}
    for record in records:
        code = (record.service_item.code if record.service_item else "").upper()
        if code.startswith("B"):
            grouped.setdefault(record.client_id, []).append(record)
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for client_id, own in grouped.items():
            client = own[0].client
            headers = ["服務日期", "案號", "個案姓名", "身分證字號", "服務項目代碼", "服務項目", "服務人員", "數量", "分鐘", "服務狀態", "備註"]
            rows = [[_report_date(r.service_date), client.case_no, client.name, client.id_no, r.service_item.code if r.service_item else "", r.service_item.name if r.service_item else "", r.employee.name if r.employee else "", r.quantity or 0, r.minutes or 0, r.status, r.notes] for r in own]
            book = xlsx_bytes_from_tables([("B碼服務紀錄", [[f"{client.case_no} {client.name} B碼服務紀錄"], headers, *rows])])
            bundle.writestr(f"{client.case_no}_{client.name}_B碼服務紀錄.xlsx", book)
    return archive.getvalue()


def simple_service_form_zip_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    """居服員紀錄表單簡易版 ZIP，逐案輸出服務紀錄。"""
    records = (report_query(ServiceRecord, filters).join(Client).join(Employee).join(ServiceItem)
               .filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end)
               .order_by(Client.case_no, ServiceRecord.service_date, ServiceRecord.id).all())
    if filters.get("supervisor"):
        records = [r for r in records if r.client.main_supervisor == filters["supervisor"]]
    grouped: dict[int, list[ServiceRecord]] = {}
    for record in records:
        grouped.setdefault(record.client_id, []).append(record)
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for own in grouped.values():
            client = own[0].client
            headers = ["服務日期", "案號", "個案姓名", "服務項目", "服務員", "數量", "分鐘", "服務狀態", "備註"]
            rows = [[_report_date(r.service_date), client.case_no, client.name, r.service_item.code if r.service_item else "", r.employee.name if r.employee else "", r.quantity or 0, r.minutes or 0, r.status, r.notes] for r in own]
            book = xlsx_bytes_from_tables([("居服員紀錄表單", [[f"{client.case_no} {client.name} 居服員紀錄"], headers, *rows])])
            bundle.writestr(f"{client.case_no}_{client.name}_居服員紀錄.xlsx", book)
    return archive.getvalue()


def employee_footprints(start, end):
    return db.session.query(EntityDocument, Employee).join(Employee, EntityDocument.entity_id == Employee.id).filter(
        EntityDocument.entity_type == "employee", EntityDocument.kind == "footprint",
        EntityDocument.recorded_on >= start, EntityDocument.recorded_on < end
    ).order_by(EntityDocument.recorded_on, Employee.code).all()


def employee_footprint_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    records = (report_query(HealthRecord, filters).filter(HealthRecord.recorded_on >= month_start, HealthRecord.recorded_on < month_end, HealthRecord.employee_id.isnot(None), HealthRecord.record_type.in_(["footprint","足跡"]))
               .order_by(HealthRecord.recorded_on, HealthRecord.id).all())
    headers = ["編號", "日期", "員工編號", "員工姓名", "紀錄類型", "定位/數值", "狀態", "備註"]
    rows = [[index, _report_date(r.recorded_on), r.employee.code if r.employee else "", r.employee.name if r.employee else "", r.record_type, r.value, r.status, r.notes] for index, r in enumerate(records, 1)]
    for doc, person in employee_footprints(month_start, month_end):
        data = _document_payload(doc.content)
        fields = data["fields"]
        rows.append([0, _report_date(doc.recorded_on), person.code, person.name, "足跡",
                     fields.get("location", ""), doc.status, fields.get("notes") or data["notes"]])
    rows.sort(key=lambda row: (row[1],row[2]))
    for index, row in enumerate(rows,1):
        row[0] = index
    title = f"{job.year_month.replace('-', '年')}月_員工足跡紀錄表"
    return xlsx_bytes_from_tables([("員工足跡紀錄表", [[title], headers, *rows])])


def epidemic_record_zip_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    records = (report_query(HealthRecord, filters).filter(HealthRecord.recorded_on >= month_start, HealthRecord.recorded_on < month_end)
               .filter(db.or_(HealthRecord.record_type.in_(["covid","flu","pcv"]), HealthRecord.record_type.contains("COVID"), HealthRecord.record_type.contains("疫苗"), HealthRecord.record_type.contains("流感"), HealthRecord.record_type.contains("肺炎")))
               .order_by(HealthRecord.recorded_on, HealthRecord.id).all())
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        headers = ["日期", "類型", "對象", "身分", "廠牌", "數值/劑次", "狀態", "備註"]
        rows = [[_report_date(r.recorded_on), r.record_type, r.client.name if r.client else r.employee.name if r.employee else "", "個案" if r.client else "員工" if r.employee else "", r.brand, r.value, r.status, r.notes] for r in records]
        bundle.writestr(f"{job.year_month.replace('-', '年')}月_員工個案防疫紀錄.xlsx", xlsx_bytes_from_tables([("防疫紀錄", [[f"{job.year_month.replace('-', '年')}月 員工個案防疫紀錄"], headers, *rows])]))
    return archive.getvalue()


def c_code_service_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    records = (report_query(ServiceRecord, filters).join(Client).join(Employee).join(ServiceItem)
               .filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end)
               .order_by(ServiceRecord.service_date, ServiceRecord.id).all())
    records = [r for r in records if (r.service_item and (r.service_item.code or "").upper().startswith("C"))]
    headers = ["編號", "身分證字號", "個案姓名", "案號", "服務日期", "服務項目代碼", "服務項目", "服務員", "督導", "數量", "分鐘", "單價", "服務金額", "服務狀態", "備註"]
    rows = [[index, r.client.id_no, r.client.name, r.client.case_no, _report_date(r.service_date), r.service_item.code, r.service_item.name, r.employee.name if r.employee else "", r.client.main_supervisor, r.quantity or 0, r.minutes or 0, r.service_item.price or 0, (r.quantity or 0) * (r.service_item.price or 0), r.status, r.notes] for index, r in enumerate(records, 1)]
    return xlsx_bytes_from_tables([("C碼服務紀錄", [[f"{job.year_month.replace('-', '年')}月 C碼服務紀錄"], headers, *rows])])


def case_monthly_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    records = report_query(ServiceRecord, filters).filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end).all()
    grouped: dict[int, list[ServiceRecord]] = {}
    for record in records:
        grouped.setdefault(record.client_id, []).append(record)
    headers = ["編號", "案號", "個案姓名", "身分證字號", "狀態", "CMS等級", "主責督導", "服務天數", "服務人次", "服務時數", "服務金額", "服務項目", "備註"]
    rows = []
    for index, client in enumerate(report_query(Client, filters).order_by(Client.case_no).all(), 1):
        own = grouped.get(client.id, [])
        rows.append([index, client.case_no, client.name, client.id_no, client.status, client.cms_level, client.main_supervisor, len({r.service_date for r in own}), sum(r.quantity or 0 for r in own), round(sum(r.minutes or 0 for r in own) / 60, 2), sum((r.quantity or 0) * (r.service_item.price or 0) for r in own if r.service_item), ", ".join(sorted({r.service_item.code for r in own if r.service_item})), client.notes])
    return xlsx_bytes_from_tables([("個案月報表", [[f"{job.year_month.replace('-', '年')}月_個案月報表"], headers, *rows])])


def institution_benefit_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    """機構效益表：以機構、服務項目及員工三個面向呈現服務產能。"""
    query = (report_query(ServiceRecord, filters).join(Client).join(Employee).join(ServiceItem)
             .filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end))
    if filters.get("supervisor"):
        query = query.filter(Client.main_supervisor == filters["supervisor"])
    records = query.order_by(ServiceRecord.service_date, ServiceRecord.id).all()
    total_minutes = sum(r.minutes or 0 for r in records)
    total_amount = sum((r.quantity or 0) * (r.service_item.price or 0) for r in records if r.service_item)
    overview = [["統計月份", job.year_month], ["服務紀錄筆數", len(records)], ["服務個案數", len({r.client_id for r in records})], ["服務員人數", len({r.employee_id for r in records})], ["服務總分鐘", total_minutes], ["服務總時數", round(total_minutes / 60, 2)], ["服務總金額", total_amount]]
    item_groups: dict[str, list[ServiceRecord]] = {}
    for r in records:
        key = f"{r.service_item.code} {r.service_item.name}" if r.service_item else "未指定"
        item_groups.setdefault(key, []).append(r)
    item_rows = [[i, key, len(rows), sum(r.quantity or 0 for r in rows), sum(r.minutes or 0 for r in rows), sum((r.quantity or 0) * (r.service_item.price or 0) for r in rows if r.service_item)] for i, (key, rows) in enumerate(sorted(item_groups.items()), 1)]
    employee_groups: dict[int, list[ServiceRecord]] = {}
    for r in records:
        employee_groups.setdefault(r.employee_id, []).append(r)
    employee_rows = []
    for i, rows in enumerate(sorted(employee_groups.values(), key=lambda values: values[0].employee.code if values[0].employee else ""), 1):
        employee = rows[0].employee
        employee_rows.append([i, employee.code if employee else "", employee.name if employee else "", len(rows), len({r.client_id for r in rows}), sum(r.minutes or 0 for r in rows), round(sum(r.minutes or 0 for r in rows) / 60, 2), sum((r.quantity or 0) * (r.service_item.price or 0) for r in rows if r.service_item)])
    return xlsx_bytes_from_tables([("機構效益", [[f"{job.year_month.replace('-', '年')}月_機構效益表"], ["指標", "數值"], *overview]), ("服務項目", [["編號", "服務項目", "服務筆數", "數量", "分鐘", "服務金額"], *item_rows]), ("員工效益", [["編號", "員工編號", "員工姓名", "服務筆數", "個案數", "服務分鐘", "服務時數", "服務金額"], *employee_rows])])


def employee_schedule_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    query = (report_query(Schedule, filters).join(Client).join(Employee).join(ServiceItem)
             .filter(Schedule.service_date >= month_start, Schedule.service_date < month_end))
    if filters.get("supervisor"):
        query = query.filter(Client.main_supervisor == filters["supervisor"])
    schedules = query.order_by(Employee.code, Schedule.service_date, Schedule.start_time, Schedule.id).all()
    headers = ["編號", "日期", "星期", "開始", "結束", "員工編號", "員工姓名", "案號", "個案姓名", "督導", "服務項目", "數量", "狀態", "備註"]
    rows = [[i, _report_date(r.service_date), ["一", "二", "三", "四", "五", "六", "日"][r.service_date.weekday()], r.start_time.strftime("%H:%M") if r.start_time else "", r.end_time.strftime("%H:%M") if r.end_time else "", r.employee.code if r.employee else "", r.employee.name if r.employee else "", r.client.case_no, r.client.name, r.client.main_supervisor, f"{r.service_item.code} {r.service_item.name}" if r.service_item else "", r.quantity or 0, r.status, r.notes] for i, r in enumerate(schedules, 1)]
    title = f"{job.year_month.replace('-', '年')}月_員工班表"
    return xlsx_bytes_from_tables([("員工班表", [[title], headers, *rows])])


def punch_location_monthly_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    attendance = report_query(Attendance, filters).filter(Attendance.work_date >= month_start, Attendance.work_date < month_end).order_by(Attendance.work_date, Attendance.id).all()
    headers = ["編號", "日期", "員工編號", "員工姓名", "上班時間", "下班時間", "上班定位", "下班定位", "出勤狀態", "備註"]
    rows = []
    for i, record in enumerate(attendance, 1):
        profile = record.employee.profile if record.employee else None
        location = f"{profile.latitude},{profile.longitude}" if profile and profile.latitude is not None and profile.longitude is not None else ""
        state = "請假" if record.has_leave else "正常" if record.clock_in and record.clock_out else "未完成"
        rows.append([i, _report_date(record.work_date), record.employee.code if record.employee else "", record.employee.name if record.employee else "", record.clock_in.strftime("%H:%M") if record.clock_in else "", record.clock_out.strftime("%H:%M") if record.clock_out else "", location, location, state, record.notes])
    if not rows:
        rows = [[i, "", e.code, e.name, "", "", f"{e.profile.latitude},{e.profile.longitude}" if e.profile and e.profile.latitude is not None else "", "", e.status, ""] for i, e in enumerate(report_query(Employee, filters).order_by(Employee.code).all(), 1)]
    return xlsx_bytes_from_tables([("打卡定位月報", [[f"{job.year_month.replace('-', '年')}月_打卡定位月報表"], headers, *rows])])


def client_service_needs_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    configured = report_query(PersonalizedServiceTime, filters).join(Client).join(ServiceItem).order_by(Client.case_no, ServiceItem.code).all()
    records = report_query(ServiceRecord, filters).filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end).all()
    actual: dict[tuple[int, int], list[ServiceRecord]] = {}
    for r in records:
        actual.setdefault((r.client_id, r.service_item_id), []).append(r)
    rows = []
    for i, setting in enumerate(configured, 1):
        own = actual.get((setting.client_id, setting.service_item_id), [])
        rows.append([i, setting.client.case_no, setting.client.name, setting.client.main_supervisor, setting.service_item.code, setting.service_item.name, setting.minutes, "是" if setting.bind_service_time else "否", len(own), sum(r.quantity or 0 for r in own), sum(r.minutes or 0 for r in own), setting.notes])
    if not rows:
        for i, ((client_id, item_id), own) in enumerate(sorted(actual.items()), 1):
            client = own[0].client; item = own[0].service_item
            rows.append([i, client.case_no, client.name, client.main_supervisor, item.code if item else "", item.name if item else "", item.unit_minutes if item else 0, "否", len(own), sum(r.quantity or 0 for r in own), sum(r.minutes or 0 for r in own), ""])
    headers = ["編號", "案號", "個案姓名", "督導", "服務項目代碼", "服務項目", "需求分鐘", "綁定服務時間", "本期服務人次", "本期數量", "本期分鐘", "備註"]
    return xlsx_bytes_from_tables([("個案服務需求", [[f"{job.year_month.replace('-', '年')}月_個案服務需求統計表"], headers, *rows])])


def client_characteristics_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    clients = report_query(Client, filters).order_by(Client.case_no).all()
    headers = ["編號", "案號", "姓名", "性別", "身分證字號", "出生日期", "CMS等級", "身心障礙", "福利身分", "服務狀態", "主責督導", "服務開始日", "縣市", "行政區", "居住狀況", "電話", "地址", "備註"]
    rows = []
    for i, client in enumerate(clients, 1):
        profile = client.profile
        rows.append([i, client.case_no, client.name, client.gender, client.id_no, _report_date(profile.birth_date) if profile else "", client.cms_level, client.disability, profile.welfare_type if profile else "", client.status, client.main_supervisor, _report_date(client.service_start), profile.city if profile else "", profile.district if profile else "", profile.living_status if profile else "", client.phone, client.address, client.notes])
    return xlsx_bytes_from_tables([("個案特性分析", [[f"{job.year_month.replace('-', '年')}月_個案特性分析"], headers, *rows])])


def service_hours_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    query = (report_query(ServiceRecord, filters).join(Client).join(Employee).join(ServiceItem)
             .filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end))
    if filters.get("supervisor"):
        query = query.filter(Client.main_supervisor == filters["supervisor"])
    records = query.order_by(ServiceRecord.service_date, ServiceRecord.id).all()
    groups: dict[int, list[ServiceRecord]] = {}
    for r in records:
        groups.setdefault(r.employee_id, []).append(r)
    rows = []
    for i, own in enumerate(sorted(groups.values(), key=lambda values: values[0].employee.code if values[0].employee else ""), 1):
        employee = own[0].employee
        minutes = sum(r.minutes or 0 for r in own)
        rows.append([i, employee.code if employee else "", employee.name if employee else "", len(own), len({r.client_id for r in own}), sum(r.quantity or 0 for r in own), minutes, round(minutes / 60, 2), sum((r.quantity or 0) * (r.service_item.price or 0) for r in own if r.service_item)])
    headers = ["編號", "員工編號", "員工姓名", "服務筆數", "服務個案數", "服務數量", "服務分鐘", "服務時數", "服務金額"]
    return xlsx_bytes_from_tables([("服務時數統計", [[f"{job.year_month.replace('-', '年')}月_服務時數統計表"], headers, *rows])])


def personalized_service_time_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    rows = []
    settings = report_query(PersonalizedServiceTime, filters).join(Client).join(ServiceItem).order_by(Client.case_no, ServiceItem.code).all()
    for i, setting in enumerate(settings, 1):
        rows.append([i, setting.client.case_no, setting.client.name, setting.client.main_supervisor, setting.service_item.code, setting.service_item.name, setting.minutes, "是" if setting.bind_service_time else "否", setting.notes])
    headers = ["編號", "案號", "個案姓名", "督導", "服務項目代碼", "服務項目", "分鐘", "綁定服務時間", "備註"]
    return xlsx_bytes_from_tables([("個人化服務時間", [["個人化服務時間設定"], headers, *rows])])


def employee_service_items_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    records = (report_query(ServiceRecord, filters).join(Client).join(Employee).join(ServiceItem)
               .filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end).all())
    groups: dict[tuple[int, int], list[ServiceRecord]] = {}
    for r in records:
        groups.setdefault((r.employee_id, r.service_item_id), []).append(r)
    rows = []
    for i, own in enumerate(sorted(groups.values(), key=lambda values: ((values[0].employee.code if values[0].employee else ""), (values[0].service_item.code if values[0].service_item else ""))), 1):
        employee, item = own[0].employee, own[0].service_item
        rows.append([i, employee.code if employee else "", employee.name if employee else "", item.code if item else "", item.name if item else "", len(own), sum(r.quantity or 0 for r in own), sum(r.minutes or 0 for r in own), round(sum(r.minutes or 0 for r in own) / 60, 2), sum((r.quantity or 0) * (item.price or 0) for r in own) if item else 0])
    headers = ["編號", "員工編號", "員工姓名", "服務項目代碼", "服務項目", "服務筆數", "數量", "分鐘", "時數", "服務金額"]
    return xlsx_bytes_from_tables([("員工服務項目", [[f"{job.year_month.replace('-', '年')}月_居服員服務項目統計表"], headers, *rows])])


def support_roster_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    records = (report_query(ServiceRecord, filters).join(Client).join(Employee).join(ServiceItem)
               .filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end)
               .order_by(ServiceRecord.service_date, ServiceRecord.id).all())
    headers = ["編號", "服務日期", "案號", "個案姓名", "督導", "支援員工編號", "支援員工", "服務項目代碼", "服務項目", "數量", "分鐘", "簽到", "簽退", "狀態", "備註"]
    rows = [[i, _report_date(r.service_date), r.client.case_no, r.client.name, r.client.main_supervisor, r.employee.code if r.employee else "", r.employee.name if r.employee else "", r.service_item.code if r.service_item else "", r.service_item.name if r.service_item else "", r.quantity or 0, r.minutes or 0, r.checkin_time.strftime("%H:%M") if r.checkin_time else "", r.checkout_time.strftime("%H:%M") if r.checkout_time else "", r.status, r.notes] for i, r in enumerate(records, 1)]
    return xlsx_bytes_from_tables([("支援報備名冊", [[f"{job.year_month.replace('-', '年')}月_支援報備名冊"], headers, *rows])])


def contract_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    contracts = report_query(Contract, filters).join(Client).order_by(Contract.end_date, Client.case_no).all()
    headers = ["編號", "合約編號", "案號", "個案姓名", "督導", "起始日", "到期日", "狀態", "備註"]
    rows = [[i, c.contract_no, c.client.case_no, c.client.name, c.client.main_supervisor, _report_date(c.start_date), _report_date(c.end_date), c.status, c.notes] for i, c in enumerate(contracts, 1)]
    return xlsx_bytes_from_tables([("附約單", [[f"{job.year_month.replace('-', '年')}月_附約單"], headers, *rows])])


def employee_total_hours_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    records = report_query(ServiceRecord, filters).filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end).all()
    rows = []
    for i, employee in enumerate(report_query(Employee, filters).order_by(Employee.code).all(), 1):
        own = [r for r in records if r.employee_id == employee.id]
        minutes = sum(r.minutes or 0 for r in own)
        rows.append([i, employee.code, employee.name, employee.status, len(own), sum(r.quantity or 0 for r in own), minutes, round(minutes / 60, 2), employee.salary_type])
    headers = ["編號", "員工編號", "員工姓名", "在職狀態", "服務筆數", "服務數量", "服務分鐘", "服務總時數", "薪資類型"]
    return xlsx_bytes_from_tables([("服務總時數", [[f"{job.year_month.replace('-', '年')}月_居家服務員服務總時數統計表"], headers, *rows])])


def annual_leave_hours_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    anchor = month_end - timedelta(days=1)
    cycle = filters.get("cycle","週年制")
    include_overtime = filters.get("overtime","是") == "是"
    def hours(start,end):
        if not start or not end:
            return 0
        span = datetime.combine(anchor,end) - datetime.combine(anchor,start)
        return span.seconds / 3600
    headers = ["編號","員工編號","員工姓名","在職狀態","到職日","週期起日","特休基準日",
               "出勤時數","加班時數","採計工時","核准特休筆數","已登錄特休時數","未填時段筆數"]
    rows = []
    staff = report_query(Employee, filters).filter(Employee.salary_type=="時薪制").order_by(Employee.code).all()
    for employee in staff:
        hire = employee.hire_date
        if hire and hire>anchor:
            continue
        first = date(anchor.year,1,1)
        if cycle=="週年制" and hire:
            year = anchor.year
            first = date(year,hire.month,min(hire.day,monthrange(year,hire.month)[1]))
            if first > anchor:
                first = date(year-1,hire.month,min(hire.day,monthrange(year-1,hire.month)[1]))
        first = max(first,hire) if hire else first
        attendance = Attendance.query.filter(Attendance.employee_id==employee.id,Attendance.work_date.between(first,anchor)).all()
        regular = sum(hours(row.clock_in,row.clock_out) for row in attendance)
        overtime = sum(hours(row.overtime_start,row.overtime_end) for row in attendance)
        leaves = LeaveRecord.query.filter(LeaveRecord.employee_id==employee.id,LeaveRecord.start_date<=anchor,
            LeaveRecord.end_date>=first,LeaveRecord.leave_type.in_(["特休","特別休假","特休假"]),
            LeaveRecord.status.in_(["已核准","同意休假"])).all()
        leaves = [row for row in leaves if not row.timing or not row.timing.revoked_at]
        timed = [row for row in leaves if row.start_date==row.end_date and row.timing and row.timing.start_time and row.timing.end_time]
        recorded = sum(hours(row.timing.start_time,row.timing.end_time) for row in timed)
        rows.append([len(rows)+1,employee.code,employee.name,employee.status,_report_date(hire),
            _report_date(first),_report_date(anchor),round(regular,2),round(overtime,2),
            round(regular+(overtime if include_overtime else 0),2),len(leaves),round(recorded,2),len(leaves)-len(timed)])
    return xlsx_bytes_from_tables([("特休時數", [[f"{anchor} 時薪制居服員特休時數表（{cycle}）"],headers,*rows])])


def client_schedule_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    schedules = (report_query(Schedule, filters).join(Client).join(Employee).join(ServiceItem)
                 .filter(Schedule.service_date >= month_start, Schedule.service_date < month_end)
                 .order_by(Client.case_no, Schedule.service_date, Schedule.start_time, Schedule.id).all())
    headers = ["編號", "案號", "個案姓名", "服務日期", "星期", "開始", "結束", "員工編號", "員工姓名", "服務項目", "數量", "狀態", "備註"]
    rows = [[i, r.client.case_no, r.client.name, _report_date(r.service_date), ["一", "二", "三", "四", "五", "六", "日"][r.service_date.weekday()], r.start_time.strftime("%H:%M") if r.start_time else "", r.end_time.strftime("%H:%M") if r.end_time else "", r.employee.code if r.employee else "", r.employee.name if r.employee else "", f"{r.service_item.code} {r.service_item.name}" if r.service_item else "", r.quantity or 0, r.status, r.notes] for i, r in enumerate(schedules, 1)]
    return xlsx_bytes_from_tables([("個案班表", [[f"{job.year_month.replace('-', '年')}月_個案班表"], headers, *rows])])


def leave_summary_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    leaves = report_query(LeaveRecord, filters).filter(LeaveRecord.start_date < month_end, LeaveRecord.end_date >= month_start).order_by(LeaveRecord.start_date, LeaveRecord.id).all()
    headers = ["編號", "員工編號", "員工姓名", "假別", "開始日期", "結束日期", "日數", "狀態", "備註"]
    rows = [[i, r.employee.code if r.employee else "", r.employee.name if r.employee else "", r.leave_type, _report_date(r.start_date), _report_date(r.end_date), max(0, (r.end_date - r.start_date).days + 1), r.status, r.notes] for i, r in enumerate(leaves, 1)]
    return xlsx_bytes_from_tables([("請假紀錄", [[f"{job.year_month.replace('-', '年')}月_請假紀錄總表"], headers, *rows])])


def g_code_form_zip_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    records = (report_query(ServiceRecord, filters).join(Client).join(Employee).join(ServiceItem)
               .filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end)
               .order_by(Client.case_no, ServiceRecord.service_date, ServiceRecord.id).all())
    grouped: dict[int, list[ServiceRecord]] = {}
    for record in records:
        if (record.service_item.code if record.service_item else "").upper().startswith("G"):
            grouped.setdefault(record.client_id, []).append(record)
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for own in grouped.values():
            client = own[0].client
            headers = ["服務日期", "案號", "個案姓名", "服務項目代碼", "服務項目", "服務員", "數量", "分鐘", "狀態", "備註"]
            rows = [[_report_date(r.service_date), client.case_no, client.name, r.service_item.code if r.service_item else "", r.service_item.name if r.service_item else "", r.employee.name if r.employee else "", r.quantity or 0, r.minutes or 0, r.status, r.notes] for r in own]
            bundle.writestr(f"{client.case_no}_{client.name}_G碼服務紀錄.xlsx", xlsx_bytes_from_tables([("G碼服務紀錄", [[f"{client.case_no} {client.name} G碼服務紀錄"], headers, *rows])]))
    return archive.getvalue()


def elderly_alone_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    clients = report_query(Client, filters).order_by(Client.case_no).all()
    selected = [c for c in clients if "獨居" in ((c.notes or "") + (c.address or "") + (c.profile.living_status if c.profile else ""))]
    if not selected:
        selected = clients
    headers = ["編號", "案號", "個案姓名", "性別", "出生日期", "身分證字號", "CMS等級", "服務狀態", "督導", "聯絡電話", "居住地址", "居住狀況", "備註"]
    rows = [[i, c.case_no, c.name, c.gender, _report_date(c.profile.birth_date) if c.profile else "", c.id_no, c.cms_level, c.status, c.main_supervisor, c.phone, c.address, c.profile.living_status if c.profile else "", c.notes] for i, c in enumerate(selected, 1)]
    return xlsx_bytes_from_tables([("獨居老人", [[f"{job.year_month.replace('-', '年')}月_高雄市獨居老人服務統計表"], headers, *rows])])


def attendance_category_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    attendance = report_query(Attendance, filters).filter(Attendance.work_date >= month_start, Attendance.work_date < month_end).order_by(Attendance.work_date, Attendance.id).all()
    leaves = report_query(LeaveRecord, filters).filter(LeaveRecord.start_date < month_end, LeaveRecord.end_date >= month_start).order_by(LeaveRecord.start_date, LeaveRecord.id).all()
    headers = ["編號", "資料類型", "日期/起日", "員工編號", "員工姓名", "出勤時間", "退勤時間", "假別", "迄日", "狀態", "備註"]
    rows = [[i, "出勤", _report_date(r.work_date), r.employee.code, r.employee.name, r.clock_in.strftime("%H:%M") if r.clock_in else "", r.clock_out.strftime("%H:%M") if r.clock_out else "", "", "", "請假" if r.has_leave else "正常", r.notes] for i, r in enumerate(attendance, 1)]
    offset = len(rows)
    rows.extend([[offset + i, "請假", _report_date(r.start_date), r.employee.code, r.employee.name, "", "", r.leave_type, _report_date(r.end_date), r.status, r.notes] for i, r in enumerate(leaves, 1)])
    return xlsx_bytes_from_tables([("出勤假別", [[f"{job.year_month.replace('-', '年')}月_員工出勤(假別)統計表"], headers, *rows])])


def respite_plan_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    records = (report_query(ServiceRecord, filters).join(Client).join(Employee).join(ServiceItem)
               .filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end).all())
    selected = [r for r in records if r.service_item and r.service_item.code.startswith(("G","S"))]
    headers = ["編號", "服務日期", "案號", "個案姓名", "服務項目", "服務員", "數量", "分鐘", "狀態", "備註"]
    rows = [[i, _report_date(r.service_date), r.client.case_no, r.client.name, f"{r.service_item.code} {r.service_item.name}" if r.service_item else "", r.employee.name if r.employee else "", r.quantity or 0, r.minutes or 0, r.status, r.notes] for i, r in enumerate(selected, 1)]
    return xlsx_bytes_from_tables([("喘息短照", [[f"{job.year_month.replace('-', '年')}月_每年喘息短照計畫報表"], headers, *rows])])


def labor_cost_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    records = report_query(ServiceRecord, filters).filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end).all()
    rules = PayrollSetting.query.filter_by(active=True).all()
    allowance = sum(row.amount for row in rules if row.setting_type == "加給")
    deduction = sum(row.amount for row in rules if row.setting_type == "預扣")
    headers = ["編號", "員工編號", "員工姓名", "薪資類型", "服務時數", "時薪", "月薪", "本薪估算", "加給", "預扣", "應發薪資", "服務收入"]
    rows = []
    for i, employee in enumerate(report_query(Employee, filters).order_by(Employee.code).all(), 1):
        own = [r for r in records if r.employee_id == employee.id]
        minutes = sum(r.minutes or 0 for r in own)
        income = sum((r.quantity or 0) * (r.service_item.price or 0) for r in own if r.service_item)
        base = employee.monthly_salary if employee.salary_type == "月薪制" else round(minutes / 60 * employee.hourly_rate)
        rows.append([i, employee.code, employee.name, employee.salary_type, round(minutes / 60, 2), employee.hourly_rate, employee.monthly_salary, base, allowance, deduction, base + allowance - deduction, income])
    return xlsx_bytes_from_tables([("人力成本", [[f"{job.year_month.replace('-', '年')}月_人力成本分析表"], headers, *rows])])


def indigenous_allowance_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    records = report_query(ServiceRecord, filters).filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end).all()
    headers = ["編號", "員工編號", "員工姓名", "身分類別", "服務筆數", "服務時數", "服務分鐘", "估算獎勵津貼", "備註"]
    rows = []
    for i, employee in enumerate(report_query(Employee, filters).order_by(Employee.code).all(), 1):
        own = [r for r in records if r.employee_id == employee.id]
        profile = employee.profile
        category = profile.nationality if profile else ""
        minutes = sum(r.minutes or 0 for r in own)
        allowance = round(minutes / 60 * 20) if category in {"原住民", "離島", "偏遠地區"} else 0
        rows.append([i, employee.code, employee.name, category, len(own), round(minutes / 60, 2), minutes, allowance, employee.notes])
    return xlsx_bytes_from_tables([("獎勵津貼", [[f"{job.year_month.replace('-', '年')}月_原民離島及偏遠地區照服員獎勵津貼清冊"], headers, *rows])])


def care_allocation_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    plans = CarePlan.query.join(Client).order_by(Client.case_no, CarePlan.effective_from.desc()).all()
    latest: dict[int, CarePlan] = {}
    for plan in plans:
        latest.setdefault(plan.client_id, plan)
    headers = ["編號", "案號", "個案姓名", "督導", "CMS等級", "核定額度", "生效日", "失效日", "服務狀態", "內容"]
    rows = [[i, p.client.case_no, p.client.name, p.client.main_supervisor, p.cms_level, p.approved_amount, _report_date(p.effective_from), _report_date(p.effective_to), p.client.status, p.content] for i, p in enumerate(latest.values(), 1)]
    return xlsx_bytes_from_tables([("照管分配", [[f"{job.year_month.replace('-', '年')}月_照管分配額度"], headers, *rows])])


def course_data(employee_id=None):
    settings = AppSetting.query.filter_by(section="certificate-course")
    if employee_id is not None:
        settings = settings.filter(AppSetting.key.in_(db.select(db.cast(Certificate.id,db.String)).where(Certificate.employee_id==employee_id)))
    return {int(row.key):json.loads(row.value or "{}") for row in settings if row.key.isdigit()}


def report_courses(filters, start, end):
    courses = course_data()
    for cert in report_query(Certificate, filters).join(Employee).order_by(Employee.code, Certificate.issued_on, Certificate.id):
        course = courses.get(cert.id, {})
        year = int(course.get("course_year") or (cert.issued_on.year if cert.issued_on else 0))
        if start.year <= year <= (end-timedelta(days=1)).year:
            yield cert, year, int(course.get("course_minutes",0)), float(course.get("course_points",0))


def certificate_annual_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    groups = {}
    for cert, year, minutes, points in report_courses(filters, month_start, month_end):
        group = groups.setdefault((year,cert.employee_id), [year,cert.employee.code,cert.employee.name,0,0,0])
        group[3] += 1
        group[4] += minutes
        group[5] = round(group[5]+points, 2)
    headers = ["進修年度","員工編號","員工姓名","證書/課程數","課程時數(分鐘)","積分點數"]
    return xlsx_bytes_from_tables([("年度積分總表", [["積分查詢年度總表"], headers, *groups.values()])])


def certificate_detail_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    headers = ["編號", "員工編號", "員工姓名", "證書/課程", "證書編號", "發證日", "到期日","進修年度","課程時數(分鐘)","積分點數","備註"]
    rows = [[i, c.employee.code, c.employee.name, c.cert_type, c.cert_no, _report_date(c.issued_on), _report_date(c.expires_on), year, minutes, points, c.notes]
            for i,(c,year,minutes,points) in enumerate(report_courses(filters, month_start, month_end),1)]
    return xlsx_bytes_from_tables([("人員課程細項", [["積分查詢人員課程細項表"], headers, *rows])])


def service_fee_detail_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    records = report_query(ServiceRecord, filters).join(Client).join(Employee).join(ServiceItem).filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end).order_by(ServiceRecord.service_date, ServiceRecord.id).all()
    headers = ["編號", "日期", "案號", "個案", "督導", "員工", "項目代碼", "項目", "數量", "分鐘", "單價", "服務金額", "狀態", "備註"]
    rows = [[i, _report_date(r.service_date), r.client.case_no, r.client.name, r.client.main_supervisor, r.employee.name if r.employee else "", r.service_item.code if r.service_item else "", r.service_item.name if r.service_item else "", r.quantity or 0, r.minutes or 0, r.service_item.price if r.service_item else 0, (r.quantity or 0) * (r.service_item.price or 0) if r.service_item else 0, r.status, r.notes] for i, r in enumerate(records, 1)]
    return xlsx_bytes_from_tables([("服務費用明細", [[f"{job.year_month.replace('-', '年')}月_服務紀錄與費用明細"], headers, *rows])])


def payroll_detail_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    return labor_cost_xlsx_bytes(job, filters, month_start, month_end)


def schedule_detail_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    schedules = report_query(Schedule, filters).join(Client).join(Employee).join(ServiceItem).filter(Schedule.service_date >= month_start, Schedule.service_date < month_end).order_by(Schedule.service_date, Schedule.start_time, Schedule.id).all()
    headers = ["編號", "日期", "開始", "結束", "案號", "個案", "督導", "員工", "服務項目", "數量", "狀態", "備註"]
    rows = [[i, _report_date(r.service_date), r.start_time.strftime("%H:%M") if r.start_time else "", r.end_time.strftime("%H:%M") if r.end_time else "", r.client.case_no, r.client.name, r.client.main_supervisor, r.employee.name if r.employee else "", f"{r.service_item.code} {r.service_item.name}" if r.service_item else "", r.quantity or 0, r.status, r.notes] for i, r in enumerate(schedules, 1)]
    return xlsx_bytes_from_tables([("班表明細", [[f"{job.year_month.replace('-', '年')}月_班表明細"], headers, *rows])])


def visit_detail_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    visits = report_query(VisitRecord, filters).join(Client).filter(VisitRecord.visit_on >= month_start, VisitRecord.visit_on < month_end).order_by(VisitRecord.visit_on, VisitRecord.id).all()
    headers = ["編號", "訪視日期", "填表日期", "案號", "個案", "督導/訪視人員", "訪視類型", "地點", "主題", "內容", "追蹤事項", "核閱"]
    rows = [[i, _report_date(r.visit_on), _report_date(r.filled_on), r.client.case_no, r.client.name, r.employee.name if r.employee else r.reviewer, r.visit_type, r.location, r.subject, r.content, r.follow_up, "是" if r.reviewed else "否"] for i, r in enumerate(visits, 1)]
    return xlsx_bytes_from_tables([("督導訪視", [[f"{job.year_month.replace('-', '年')}月_督導訪視紀錄"], headers, *rows])])


def epidemic_detail_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    records = report_query(HealthRecord, filters).filter(HealthRecord.recorded_on >= month_start, HealthRecord.recorded_on < month_end).order_by(HealthRecord.recorded_on, HealthRecord.id).all()
    headers = ["編號", "日期", "類型", "對象", "身分", "廠牌", "數值/劑次", "狀態", "備註"]
    rows = [[i, _report_date(r.recorded_on), r.record_type, r.client.name if r.client else r.employee.name if r.employee else "", "個案" if r.client else "員工" if r.employee else "", r.brand, r.value, r.status, r.notes] for i, r in enumerate(records, 1)]
    return xlsx_bytes_from_tables([("防疫紀錄", [[f"{job.year_month.replace('-', '年')}月_防疫紀錄"], headers, *rows])])


def form_evaluation_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    forms = FormRecord.query.join(Client).filter(FormRecord.filled_on >= month_start, FormRecord.filled_on < month_end).order_by(FormRecord.filled_on, FormRecord.id).all()
    headers = ["編號", "填表日期", "案號", "個案", "督導", "表單", "下次評估", "填寫人", "狀態", "內容"]
    rows = [[i, _report_date(r.filled_on), r.client.case_no, r.client.name, r.client.main_supervisor, r.form_type, _report_date(r.next_review_on), r.filled_by, r.status, r.content] for i, r in enumerate(forms, 1)]
    return xlsx_bytes_from_tables([("表單評估", [[f"{job.year_month.replace('-', '年')}月_表單評估總表"], headers, *rows])])


def attendance_leave_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    return attendance_category_xlsx_bytes(job, filters, month_start, month_end)


def contract_expiry_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    contracts = report_query(Contract, filters).join(Client).filter(db.or_(Contract.end_date.is_(None), Contract.end_date >= month_start, Contract.end_date < month_end)).order_by(Contract.end_date, Contract.id).all()
    headers = ["編號", "合約編號", "案號", "個案", "起始日", "到期日", "狀態", "備註"]
    rows = [[i, c.contract_no, c.client.case_no, c.client.name, _report_date(c.start_date), _report_date(c.end_date), c.status, c.notes] for i, c in enumerate(contracts, 1)]
    return xlsx_bytes_from_tables([("合約到期", [[f"{job.year_month.replace('-', '年')}月_合約到期清單"], headers, *rows])])


def client_status_history_xlsx_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    histories = ClientStatusHistory.query.join(Client).filter(ClientStatusHistory.created_at >= datetime.combine(month_start, datetime.min.time()), ClientStatusHistory.created_at < datetime.combine(month_end, datetime.min.time())).order_by(ClientStatusHistory.created_at, ClientStatusHistory.id).all()
    headers = ["編號", "異動時間", "案號", "個案", "狀態", "開始日", "結束日", "原因", "備註"]
    rows = [[i, h.created_at.strftime("%Y-%m-%d %H:%M"), h.client.case_no, h.client.name, h.status, _report_date(h.start_date), _report_date(h.end_date), h.reason, h.notes] for i, h in enumerate(histories, 1)]
    return xlsx_bytes_from_tables([("個案狀態異動", [[f"{job.year_month.replace('-', '年')}月_個案狀態異動"], headers, *rows])])


CENTRAL_SERVICE_HEADERS = ["身分證字號", "服務日期(請輸入7碼)", "服務項目代碼", "服務類別\n1.補助\n2.自費", "數量\n僅整數", "單價", "服務人員身分證", "起始時段-小時\n(24小時制)", "起始時段-分鐘", "結束時段-小時\n(24小時制)", "結束時段-分鐘", "備註(時數)", "不申報AA09填1", "訪視未遇填1", "C碼必填-復能目標達成情形\n1.尚未滿服務組數\n2.滿服務組數且已達復能目標\n3.滿服務組數但尚未達復能目標\n4.未滿服務組數已結案，且已達復能目標\n5.未滿服務組數已結案，但未達復能目標", "C碼必填-復能目標", "C碼必填-指導對象", "C碼必填-服務內容", "C碼必填-指導建議摘要", "OT01必填-餐別\n1.早餐\n2.午餐\n3.晚餐", "BD03、DA01使用-出發地", "BD03、DA01使用-目的地", "BD03、DA01使用-出發地(緯度)", "BD03、DA01使用-出發地(經度)", "BD03、DA01使用-目的地(緯度)", "BD03、DA01使用-目的地(經度)", "BD03、DA01使用-里程數(公里)", "BD03、DA01使用-車號", "BD03必填-服務使用類型\n1.社區式長照機構\n2.社區服務據點(不含身障類)\n3.輔具中心\n4.身障日間照顧服務", "個案姓名"]
CENTRAL_MAIN_HEADERS = CENTRAL_SERVICE_HEADERS[:12] + ["服務人員身分證2", "服務人員身分證3", "服務人員身分證4", "服務人員身分證5"] + CENTRAL_SERVICE_HEADERS[12:-1]
CENTRAL_ERROR_HEADERS = ["錯誤清單", "EXCEL行數", "身分證字號", "個案姓名", "服務日期(請輸入7碼)", "服務項目代碼", "服務類別\n1.補助\n2.自費", "數量\n僅整數", "單價", "服務員姓名", "服務人員身分證", "起始時段-小時\n(24小時制)", "起始時段-分鐘", "結束時段-小時\n(24小時制)", "結束時段-分鐘", "備註", "服務人員身分證2", "服務人員身分證3", "服務人員身分證4", "服務人員身分證5", "不申報AA09填1", "訪視未遇填1", "C碼必填-復能目標達成情形", "C碼必填-復能目標", "C碼必填-指導對象", "C碼必填-服務內容", "C碼必填-指導建議摘要", "OT01必填-餐別", "BD03、DA01使用-出發地", "BD03、DA01使用-目的地", "BD03、DA01使用-出發地(緯度)", "BD03、DA01使用-出發地(經度)", "BD03、DA01使用-目的地(緯度)", "BD03、DA01使用-目的地(經度)", "BD03、DA01使用-里程數(公里)", "BD03、DA01使用-車號", "BD03必填-服務使用類型"]


def legacy_xls_bytes(sheet_tables: list[tuple[str, list[str], list[list[object]]]]) -> bytes:
    """Write an Excel 2003 SpreadsheetML workbook with an .xls filename."""
    from xml.sax.saxutils import escape

    def value(v: object) -> str:
        if v is None:
            return ""
        if isinstance(v, (date, datetime)):
            return v.strftime("%Y-%m-%d")
        if isinstance(v, time):
            return v.strftime("%H:%M")
        return str(v)

    pieces = ['<?xml version="1.0" encoding="UTF-8"?>', '<?mso-application progid="Excel.Sheet"?>', '<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" xmlns:o="urn:schemas-microsoft-com:office:office" xmlns:x="urn:schemas-microsoft-com:office:excel" xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">', '<Styles><Style ss:ID="Default" ss:Name="Normal"><Font ss:FontName="Arial" ss:Size="10"/></Style><Style ss:ID="Header"><Font ss:Bold="1"/><Interior ss:Color="#D9EAF7" ss:Pattern="Solid"/><Alignment ss:WrapText="1" ss:Vertical="Center"/></Style></Styles>']
    for sheet_name, headers, rows in sheet_tables:
        pieces.append(f'<Worksheet ss:Name="{escape(sheet_name[:31])}"><Table ss:ExpandedColumnCount="{len(headers)}" ss:ExpandedRowCount="{len(rows) + 1}">')
        pieces.append('<Row>' + ''.join(f'<Cell ss:StyleID="Header"><Data ss:Type="String">{escape(value(header))}</Data></Cell>' for header in headers) + '</Row>')
        for row in rows:
            cells = list(row) + [""] * max(0, len(headers) - len(row))
            pieces.append('<Row>' + ''.join(f'<Cell><Data ss:Type="String">{escape(value(cell))}</Data></Cell>' for cell in cells[:len(headers)]) + '</Row>')
        pieces.append('</Table></Worksheet>')
    pieces.append('</Workbook>')
    return ''.join(pieces).encode("utf-8")


def central_service_xls_bytes(job: ReportJob, filters: dict, month_start: date, month_end: date) -> bytes:
    """Create the same multi-sheet申報 workbook shape as Luna's .xls export."""
    query = report_query(ServiceRecord, filters).join(Client).join(Employee).join(ServiceItem).filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end)
    if filters.get("supervisor"):
        query = query.filter(Client.main_supervisor == filters["supervisor"])
    records = query.order_by(ServiceRecord.service_date, ServiceRecord.id).all()

    def roc_date(value: date | None) -> str:
        return f"{value.year - 1911:03d}{value.month:02d}{value.day:02d}" if value else ""

    def hours(value: time | None) -> str:
        return str(value.hour) if value else ""

    def minutes(value: time | None) -> str:
        return str(value.minute) if value else ""

    def record_row(record: ServiceRecord, include_name: bool = True, extra_staff: bool = False) -> list[object]:
        start = record.checkin_time
        end = record.checkout_time
        code = record.service_item.code if record.service_item else ""
        row = [record.client.id_no, roc_date(record.service_date), code, 2 if record.service_item and record.service_item.item_type == "自費" else 1, record.quantity or 0, record.service_item.price if record.service_item else 0, record.employee.profile.id_no if record.employee and record.employee.profile else "", hours(start), minutes(start), hours(end), minutes(end), record.notes or ""]
        if extra_staff:
            row.extend(["", "", "", ""])
        row.extend([""] * (17 if extra_staff else 17))
        if include_name:
            row.append(record.client.name)
        return row

    def matches(code: str, group: str) -> bool:
        if group == "AA03":
            return code.startswith("AA03")
        return code.startswith(group)

    sheets: list[tuple[str, list[str], list[list[object]]]] = []
    main_rows = [record_row(record, include_name=False, extra_staff=True) for record in records if (record.service_item and record.service_item.code[:1] in {"B", "C", "G", "O", "S"})]
    sheets.append(("中央服務紀錄(BCGOS碼)", CENTRAL_MAIN_HEADERS, main_rows))
    sheets.append(("中央服務紀錄(BCGOS碼)+錯誤說明", CENTRAL_ERROR_HEADERS, []))
    for group, label in [("B", "B碼"), ("C", "C碼"), ("G", "G碼"), ("A", "A碼"), ("AA03", "AA03碼"), ("R", "R碼"), ("D", "D碼"), ("S", "S碼")]:
        if "detail_pages" in filters and group not in filters["detail_pages"]:
            continue
        group_rows = [record_row(record, include_name=True) for record in records if record.service_item and matches(record.service_item.code, group)]
        sheets.append((f"中央服務紀錄({label})+姓名", CENTRAL_SERVICE_HEADERS, group_rows))
    try:
        import xlwt
    except ImportError:
        return legacy_xls_bytes(sheets)
    workbook = xlwt.Workbook(encoding="utf-8")
    header_style = xlwt.easyxf("font: bold on; align: wrap on, vert centre; pattern: pattern solid, fore_colour pale_blue; borders: left thin, right thin, top thin, bottom thin;")
    body_style = xlwt.easyxf("align: wrap on, vert centre; borders: left thin, right thin, top thin, bottom thin;")
    for sheet_name, headers, rows in sheets:
        sheet = workbook.add_sheet(sheet_name[:31])
        sheet.row(0).height_mismatch = True
        sheet.row(0).height = 900
        for column, header in enumerate(headers):
            sheet.write(0, column, header, header_style)
            sheet.col(column).width = min(max(len(header.replace("\n", "")) * 256 + 512, 2500), 12000)
        for row_number, row in enumerate(rows, 1):
            for column, cell in enumerate((list(row) + [""] * len(headers))[:len(headers)]):
                sheet.write(row_number, column, "" if cell is None else str(cell), body_style)
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


# Builder, time selector, allowed service code groups, optional fields.
REPORTS = {
    "個案總表": (client_summary_zip_bytes, "month", "", "summary supervisor"),
    "服務紀錄總表": (service_record_xlsx_bytes, "month", "ABGSCRDO", "unpunched"),
    "中央服務紀錄": (central_service_xls_bytes, "month", "ABGSCRDO", "supervisor deputy worker_supervisor worker_deputy category id_no exclude funding detail_pages"),
    "中央服務紀錄(區間)": (central_service_xls_bytes, "dates", "ABGSCRDO", "supervisor deputy worker_supervisor worker_deputy category id_no exclude funding detail_pages"),
    "薪資報表": (salary_xlsx_bytes, "month", "", "salary_type salary_pages planned"),
    "居服員績效表": (performance_xlsx_bytes, "month", "", ""),
    "個案收費單": (client_fee_zip_bytes, "dates", "BGSCRDO", "worker_supervisor client_id funding fee_options disability_only planned per_worker"),
    "督導績效報表": (supervision_performance_xlsx_bytes, "month", "", "funding"),
    "身心障礙者居家照顧服務成果": (disability_outcome_xlsx_bytes, "month", "", "age_limit"),
    "居服員拆帳表": (split_service_xlsx_bytes, "month", "ABGSCRDO", "worker_category planned worker_details"),
    "居服員拆帳表(A碼均分)": (split_service_xlsx_bytes, "month", "ABGSCRDO", "worker_category planned worker_details"),
    "員工出勤表": (employee_attendance_xlsx_bytes, "month", "ABGSCRDO", "worker_supervisor schedule_only case_numbers hour_stats"),
    "員工總表": (employee_summary_xlsx_bytes, "month", "", ""),
    "排班超過核定數量表": (schedule_over_limit_xlsx_bytes, "month", "", "plan_mode"),
    "個案收據": (receipt_zip_bytes, "dates", "BGSCRO", "supervisor deputy worker_supervisor worker_deputy client_id employee_id funding fee_options planned per_worker receipt_summary subsidy_total gross_total"),
    "個案收據簡版(收據報表)": (receipt_zip_bytes, "months", "BGSCRO", "supervisor deputy worker_supervisor worker_deputy client_id employee_id fee_options receipt_summary"),
    "長照服務統計(聯護系統)": (care_management_xlsx_bytes, "month", "BGSCRD", "funding"),
    "長照服務統計(聯護系統)(區間)": (care_management_xlsx_bytes, "dates", "BGSCRD", "funding"),
    "生理量測報表": (body_measurement_xlsx_bytes, "dates", "", "client_id category"),
    "長期照顧十年計畫(居家服務)": (ten_year_plan_xlsx_bytes, "year", "", ""),
    "員工體溫統計表": (employee_temperature_xlsx_bytes, "dates", "", ""),
    "督導訪視紀錄總表": (supervisor_visit_summary_xlsx_bytes, "dates", "", "client_id visit_worker"),
    "居服員紀錄表單(高雄市-B碼)": (b_code_form_zip_bytes, "month", "", "client_id"),
    "員工足跡紀錄表": (employee_footprint_xlsx_bytes, "month", "", ""),
    "防疫紀錄表": (epidemic_record_zip_bytes, "dates", "", "client_id employee_id vaccine"),
    "C碼服務紀錄": (c_code_service_xlsx_bytes, "month", "", "supervisor deputy worker_supervisor worker_deputy category"),
    "個案月報表": (case_monthly_xlsx_bytes, "year", "", ""),
    "個案收據(區間)": (receipt_zip_bytes, "months", "BGSCRO", "client_id employee_id fee_options receipt_summary"),
    "機構效益表": (institution_benefit_xlsx_bytes, "months", "ABGSCRDO", "category"),
    "員工班表": (employee_schedule_xlsx_bytes, "dates", "ABGSCRDO", "worker_supervisor worker_deputy employee_id"),
    "打卡定位月報表": (punch_location_monthly_xlsx_bytes, "month", "", ""),
    "個案服務需求統計表": (client_service_needs_xlsx_bytes, "year", "", ""),
    "個案特性分析": (client_characteristics_xlsx_bytes, "year", "", ""),
    "服務時數統計表": (service_hours_xlsx_bytes, "year", "", ""),
    "個人化服務時間": (personalized_service_time_xlsx_bytes, "none", "", ""),
    "居服員服務項目統計表": (employee_service_items_xlsx_bytes, "month", "BGSCR", ""),
    "支援報備名冊": (support_roster_xlsx_bytes, "month", "", "supervisor employee_id worker_category"),
    "附約單": (contract_xlsx_bytes, "month", "", "client_id"),
    "居家服務員服務總時數統計表": (employee_total_hours_xlsx_bytes, "month", "BGSCRDO", ""),
    "時薪制居服員特休時數表": (annual_leave_hours_xlsx_bytes, "leave", "", "cycle reference_day employee_status overtime hire_year"),
    "個案收據(高雄客製化)": (receipt_zip_bytes, "month", "BGSCRO", "supervisor deputy worker_supervisor worker_deputy client_id employee_id funding fee_options receipt_summary planned"),
    "居服員紀錄表單(高雄市-G碼)": (g_code_form_zip_bytes, "month", "", "client_id"),
    "個案班表": (client_schedule_xlsx_bytes, "dates", "BGSCRO", "supervisor deputy client_id"),
    "請假紀錄總表": (leave_summary_xlsx_bytes, "month", "", ""),
    "居服員紀錄表單(簡易版)": (simple_service_form_zip_bytes, "month", "ABGSCRDO", "supervisor deputy worker_supervisor worker_deputy client_id employee_id funding"),
    "高雄市獨居老人服務統計表": (elderly_alone_xlsx_bytes, "months", "", "supervisor deputy"),
    "每年喘息短照計畫報表": (respite_plan_xlsx_bytes, "dates", "GS", "supervisor deputy"),
    "人力成本分析表": (labor_cost_xlsx_bytes, "months", "", "client_id employee_id"),
    "原民離島及偏遠地區照服員獎勵津貼清冊": (indigenous_allowance_xlsx_bytes, "month", "BGS", ""),
    "照管分配額度": (care_allocation_xlsx_bytes, "year", "", ""),
    "積分查詢年度總表": (certificate_annual_xlsx_bytes, "years", "", "employee_id"),
    "積分查詢人員課程細項表": (certificate_detail_xlsx_bytes, "years", "", "employee_id"),
    "員工出勤(假別)統計表": (attendance_category_xlsx_bytes, "month", "", ""),
    "服務紀錄與費用明細": (service_fee_detail_xlsx_bytes, "month", "", ""),
    "薪資與拆帳明細": (payroll_detail_xlsx_bytes, "month", "", ""),
    "班表明細": (schedule_detail_xlsx_bytes, "month", "", ""),
    "督導訪視紀錄": (visit_detail_xlsx_bytes, "month", "", ""),
    "防疫紀錄": (epidemic_detail_xlsx_bytes, "month", "", ""),
    "表單評估總表": (form_evaluation_xlsx_bytes, "month", "", ""),
    "差勤與請假": (attendance_leave_xlsx_bytes, "month", "", ""),
    "合約到期清單": (contract_expiry_xlsx_bytes, "month", "", ""),
    "個案狀態異動": (client_status_history_xlsx_bytes, "month", "", ""),
}
EXTRA_REPORTS = ["員工出勤(假別)統計表","服務紀錄與費用明細","薪資與拆帳明細","班表明細","督導訪視紀錄","防疫紀錄","表單評估總表","差勤與請假","合約到期清單","個案狀態異動"]

def report_settings(name):
    _, period, codes, fields = REPORTS[name]
    return dict(period=period, codes=codes, fields=fields.split())


def report_period(job, filters):
    start = date.fromisoformat(job.year_month + "-01")
    end = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
    if filters.get("from") and filters.get("through"):
        return date.fromisoformat(filters["from"]), date.fromisoformat(filters["through"]) + timedelta(days=1)
    if job.report_type != "個案總表" and filters.get("service_start") and filters.get("service_end"):
        return parse_date(filters["service_start"]), parse_date(filters["service_end"]) + timedelta(days=1)
    return start, end


def read_report_form(name, form):
    settings = report_settings(name)
    mode = settings["period"]
    fields = settings["fields"]
    default = date.today().strftime("%Y-%m")
    month = form.get("year_month") or default
    if mode == "month" and form.get("year"):
        month = form["year"] + "-" + month[-2:]
    start = date.fromisoformat(month + "-01")
    finish = start.replace(day=monthrange(start.year, start.month)[1])
    if mode == "dates" and (form.get("from") or form.get("through")):
        start = date.fromisoformat(form.get("from", ""))
        finish = date.fromisoformat(form.get("through", ""))
    elif mode == "leave" and form.get("reference_day"):
        finish = date.fromisoformat(form["reference_day"])
        start = finish.replace(day=1)
    elif mode == "months":
        start = date.fromisoformat((form.get("first_month") or month) + "-01")
        last = date.fromisoformat((form.get("last_month") or month) + "-01")
        finish = last.replace(day=monthrange(last.year, last.month)[1])
    elif mode in ("years", "year"):
        year = int(form.get("year") or start.year)
        start = date(year, 1, 1)
        finish = date(int(form.get("end_year") or year) if mode == "years" else year, 12, 31)
    if finish < start or not (2000 <= start.year <= finish.year <= 2100):
        raise ValueError("請確認起訖日期，結束日不得早於開始日。")
    if name == "每年喘息短照計畫報表" and (finish-start).days > 730:
        raise ValueError("喘息短照計畫的查詢區間最多兩年。")
    filters = {"from": start.isoformat(), "through": finish.isoformat()}
    for field in fields:
        if form.get(field):
            filters[field] = form[field].strip()
    if "salary_pages" in fields and "select_salary_pages" in form:
        filters["salary_pages"] = [v for v in form.getlist("salary_pages") if v in ("daily","leave","total")]
    if "summary" in fields:
        if "summary_filters" in form and not form.getlist("status"):
            raise ValueError("請至少選一種服務狀態。")
        filters.update(status=form.getlist("status"), records_only="records_only" in form,
                       service_start=form.get("service_start",""), service_end=form.get("service_end",""),
                       price_mode=form.get("price_mode", "一般價"))
        for key in ("service_start","service_end"):
            if filters[key]:
                date.fromisoformat(filters[key])
        if filters["service_start"] and filters["service_end"]:
            require_date_order(parse_date(filters["service_start"]), parse_date(filters["service_end"]), "個案服務")
    if "funding" in fields and "funding_options" in form:
        chosen = set(form.getlist("funding")) & {"補助","自費"}
        if not chosen:
            raise ValueError("請選擇補助或自費。")
        filters["funding"] = chosen.pop() if len(chosen)==1 else ""
    if "detail_pages" in fields and "select_pages" in form:
        filters["detail_pages"] = form.getlist("detail_pages")
    if "age_limit" in fields:
        for key in ("age_min","age_max"):
            if form.get(key):
                if not form[key].isdigit() or not 0 <= int(form[key]) <= 130:
                    raise ValueError("請輸入 0 至 130 歲。")
                filters[key] = form[key]
        if int(filters.get("age_min",0))>=int(filters.get("age_max",131)):
            raise ValueError("請確認上下限年齡。")
    if "fee_options" in fields and form.get("fee_options")=="1":
        filters["show_id"] = "show_id" in form
        filters["show_worker"] = "show_worker" in form
        filters["charge_types"] = form.getlist("charge_types")
        if not filters["charge_types"]:
            raise ValueError("請選擇需收費或免收費個案。")
    if "unpunched" in fields:
        filters["include_unscheduled"] = "unpunched" in form
    if settings["codes"] and "has_codes" in form:
        filters["codes"] = [c for c in settings["codes"] if c in form.getlist("codes")]
        if not filters["codes"]:
            raise ValueError("請至少選一種服務碼。")
    return start.strftime("%Y-%m"), filters


def report_filename(job, filters):
    name = job.report_type
    start, end = report_period(job, filters)
    last = end - timedelta(days=1)
    creator = job.created_by or "系統"
    month = start.strftime("%Y年%m月")
    prefix = {"year": f"{start.year}年", "dates": f"{start:%Y年%m月%d日}_至_{last:%Y年%m月%d日}",
              "months": f"{month}_至_{last:%Y年%m月}", "years": f"{start.year}年_至_{last.year}年"}.get(
                  REPORTS[name][1], month)
    title = {"薪資報表":"薪資報表(107年新制)", "個案收費單":"個案收費單(標準版)", "督導績效報表":"督導績效表",
             "生理量測報表":"生理量測總表(依照個案分頁)", "個案收據":f"個案收據(依打卡時間產出)_{creator}建立",
             "個案收據(區間)":f"個案收據(依打卡時間產出)_{creator}建立", "防疫紀錄表":"_員工個案防疫紀錄表"}.get(name, name)
    if name.startswith("中央服務紀錄"):
        title = "新基準中央服務紀錄" if name.endswith("(區間)") else f"新基準中央服務紀錄_{creator}建立"
    if name == "照管分配額度":
        return f"照管分配比對_{job.created_at:%Y%m%d%H%M%S}.xlsx"
    if name == "個案收據(高雄客製化)":
        title = f"{name}_{creator}建立"
    if name.startswith("居服員紀錄表單"):
        title = name.replace("紀錄表單","紀錄單")
    if name == "個案收據(區間)":
        prefix = f"{month}-{last:%m月}" if start.year == last.year else f"{month}-{last:%Y年%m月}"
        selected = "".join(filters.get("codes") or [])
        suffix = f"(僅匯出{selected}碼)" if selected and selected != "BGSCRO" else ""
        title = f"{name}{suffix}_{creator}建立"
    if name == "防疫紀錄表":
        prefix = f"{start}~{last}"
    if name.startswith("長照服務統計"):
        prefix = f"{start}~{last}" if name.endswith("(區間)") else month
        title = f"護聯統計表_{job.created_at:%Y%m%d%H%M%S}"
    extension = REPORTS[name][0].__name__.split("_")[-2]
    return re.sub(r'[\\/:*?"<>|\r\n]', "_", f"{prefix}_{title}.{extension}")


def job_filters(job):
    try:
        values = json.loads(job.filters or "{}")
        return values if isinstance(values, dict) else {}
    except ValueError:
        return {}


def setting_value(section: str, key: str, fallback: str = "") -> str:
    row = AppSetting.query.filter_by(section=section, key=key).first()
    return row.value if row else fallback


def save_setting(section: str, key: str, value: str) -> None:
    row = AppSetting.query.filter_by(section=section, key=key).first() or AppSetting(section=section, key=key)
    row.value = value
    db.session.add(row)


def detail_export(kind, title, rows, fields):
    headers = ["編碼","標題","紀錄日期","狀態",*[f[1] for f in fields],"備註","建立者"]
    values = [headers]
    for row in rows:
        payload = _document_payload(row.content)
        values.append([row.id,row.title,row.recorded_on.isoformat(),row.status,
                       *[payload["fields"].get(f[0],"") for f in fields],payload["notes"],row.created_by])
    workbook = xlsx_bytes_from_tables([(title,[*values])])
    if kind!="care-evaluation":
        return send_file(io.BytesIO(workbook),as_attachment=True,download_name=title+".xlsx")
    output = io.BytesIO()
    with zipfile.ZipFile(output,"w",compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(title+".xlsx",workbook)
        for row in rows:
            if row.attachment_data:
                name = re.sub(r'[\\/:*?"<>|\x00-\x1f]',"_",row.attachment_name or "附件")
                archive.writestr(f"附件/{row.id}_{name}",row.attachment_data)
    output.seek(0)
    return send_file(output,as_attachment=True,download_name=title+".zip")


def annual_limits(client_id):
    raw = setting_value("client-annual-quota", str(client_id), "[]")
    return json.loads(raw or "[]")


def annual_rows(client_id):
    for entry in annual_limits(client_id):
        for line in entry["items"]:
            used = db.session.query(db.func.sum(ServiceRecord.quantity)).filter(
                ServiceRecord.client_id==client_id,ServiceRecord.service_item_id==line["item_id"],
                ServiceRecord.service_date>=date.fromisoformat(entry["start"]),
                ServiceRecord.service_date<=date.fromisoformat(entry["end"])).scalar() or 0
            yield dict(**entry, **line, used=used, remaining=max(0,line["available"]-used))


def update_annual_limits(client, form):
    entries = annual_limits(client.id)
    uid = form.get("quota_id","")
    if uid and not any(r["id"]==uid for r in entries):
        abort(404)
    entries = [r for r in entries if r["id"]!=uid]
    if form["action"]=="quota_delete":
        if not uid or current_user.role!="管理員":
            abort(403)
        verb = "刪除"
    else:
        from uuid import uuid4
        start = date.fromisoformat(form["start"])
        end = date.fromisoformat(form["end"])
        require_date_order(start,end,"分配年度")
        if (end-start).days>365:
            raise ValueError("分配期間不可超過一年。")
        if any(r["start"]<=end.isoformat() and r["end"]>=start.isoformat() for r in entries):
            raise ValueError("此期間已有額度，請編輯原紀錄。")
        items = []
        for code in ("GA09","SC09"):
            item = ServiceItem.query.filter_by(code=code).first()
            qty = safe_int(form.get("qty_"+code))
            available = safe_int(form.get("available_"+code))
            if not 0<=available<=qty<=99999:
                raise ValueError("可用數量須在 0 與補助數量之間。")
            if qty:
                if not item:
                    raise ValueError(f"請先在服務項目設定 {code}。")
                items.append(dict(code=code,item_id=item.id,name=item.name,qty=qty,available=available,price=item.price))
        if not items:
            raise ValueError("請至少填寫一項補助數量。")
        verb = "修改" if uid else "新增"
        entries.append(dict(id=uid or uuid4().hex,start=start.isoformat(),end=end.isoformat(),items=items,
                            notes=form.get("notes","").strip()))
    save_setting("client-annual-quota",str(client.id),json.dumps(sorted(entries,key=lambda r:r["start"],reverse=True),ensure_ascii=False))
    log_action("每年額度設定",verb,client.name)


def detail_snapshot(person, profile):
    fields = {"name":"姓名","gender":"性別","status":"狀態","case_no":"案號","code":"員工編號",
              "cms_level":"CMS等級","service_start":"服務開始日期","hire_date":"到職日",
              "supervisor":"主責督導","main_supervisor":"督導員","deputy_supervisor":"副督導",
              "category":"分類","service_end":"服務結束日期","leave_date":"離職日","job_type":"職務類別",
              "weekly_hours":"每週最大工時","welfare_type":"福利身份別","source":"來源"}
    return {title: str(getattr(obj, key) or "") for obj in (person,profile)
            for key,title in fields.items() if hasattr(obj,key)}


def record_detail_edit(person, profile, before):
    kind = "client" if isinstance(person, Client) else "employee"
    event = AuditLog(module="個案" if kind=="client" else "員工", action="儲存",
                     target=person.name, actor=current_user.name)
    db.session.add(event)
    db.session.flush()
    changes = [[key,value,before.get(key,"")] for key,value in detail_snapshot(person,profile).items()
               if value != before.get(key,"")]
    save_setting("detail-audit",str(event.id),json.dumps([kind,person.id,changes],ensure_ascii=False))


def detail_history(person):
    kind = "client" if isinstance(person, Client) else "employee"
    module = "個案" if kind=="client" else "員工"
    binding = db.and_(AppSetting.section=="detail-audit",AppSetting.key==db.cast(AuditLog.id,db.String))
    linked = AppSetting.value.startswith(f'["{kind}", {person.id}, ')
    legacy = db.and_(AppSetting.id.is_(None),AuditLog.module==module,
                     db.or_(AuditLog.target==person.name,AuditLog.target.startswith(person.name+":",autoescape=True)))
    events = db.session.query(AuditLog,AppSetting).outerjoin(AppSetting,binding).filter(
        db.or_(linked,legacy)).order_by(AuditLog.created_at.desc(),AuditLog.id.desc()).limit(100)
    for event,meta in events:
        changes = json.loads(meta.value)[2] if meta else []
        for change in changes or [("","","")]:
            yield event, *change


def log_action(module: str, action: str, target: str = "") -> None:
    actor = current_user.name if getattr(current_user, "is_authenticated", False) else "system"
    db.session.add(AuditLog(module=module, action=action, target=target, actor=actor))


def active_supervisor_names() -> list[str]:
    """Return selectable supervisors from active employee records."""
    rows = Employee.query.filter(Employee.status == "在職").order_by(Employee.name).all()
    return sorted({row.name for row in rows if any(label in (row.role or "") for label in ("督導", "主任", "管理"))})


def supervision_assignment_counts(supervisor_name: str) -> dict[str, int]:
    return {
        "clients": Client.query.filter(Client.main_supervisor == supervisor_name).count(),
        "client_deputies": Client.query.filter(Client.deputy_supervisor == supervisor_name).count(),
        "employees": Employee.query.filter(Employee.supervisor == supervisor_name).count(),
        "employee_deputies": EmployeeProfile.query.filter(EmployeeProfile.deputy_supervisor == supervisor_name).count(),
    }


def transfer_supervision_assignments(source_name: str, target_name: str) -> dict[str, int]:
    if not source_name or not target_name or source_name == target_name:
        raise ValueError("請選擇不同的接任督導。")
    if target_name not in active_supervisor_names():
        raise ValueError("接任者必須是在職的督導員、主任或管理員。")
    counts = supervision_assignment_counts(source_name)
    Client.query.filter(Client.main_supervisor == source_name).update({Client.main_supervisor: target_name}, synchronize_session=False)
    Client.query.filter(Client.deputy_supervisor == source_name).update({Client.deputy_supervisor: target_name}, synchronize_session=False)
    Employee.query.filter(Employee.supervisor == source_name).update({Employee.supervisor: target_name}, synchronize_session=False)
    EmployeeProfile.query.filter(EmployeeProfile.deputy_supervisor == source_name).update({EmployeeProfile.deputy_supervisor: target_name}, synchronize_session=False)
    return counts


def apply_client_status(
    client: Client,
    next_status: str,
    start_date: date,
    end_date: Optional[date] = None,
    reason: str = "",
    notes: str = "",
) -> bool:
    """Change client status and keep one coherent, non-overlapping history."""
    if next_status not in {"服務中", "暫停", "結案"}:
        raise ValueError("不支援的個案狀態。")
    require_date_order(start_date, end_date, "狀態")
    reason = reason.strip()
    if next_status in {"暫停", "結案"} and not reason:
        raise ValueError(f"請填寫{next_status}原因，方便日後追蹤。")
    if client.status == next_status:
        return False

    previous = ClientStatusHistory.query.filter_by(client_id=client.id).order_by(
        ClientStatusHistory.start_date.desc(), ClientStatusHistory.id.desc()
    ).first()
    if previous and previous.end_date is None:
        previous.end_date = max(previous.start_date, start_date - timedelta(days=1))

    client.status = next_status
    client.notes = notes or client.notes
    if client.profile:
        if next_status == "結案":
            client.profile.service_end = start_date
        elif next_status == "服務中":
            client.profile.service_end = None
    db.session.add(ClientStatusHistory(
        client_id=client.id,
        status=next_status,
        start_date=start_date,
        end_date=end_date,
        reason=reason,
        notes=notes,
    ))
    return True


def import_lcms_client(payload: bytes, filename: str) -> tuple[Client, bool, dict[str, object]]:
    data = parse_lcms_html(payload)
    source_id = str(data["source_id"])
    source_record = ExternalRecord.query.filter_by(entity_type="client", source_system="LCMS", source_id=source_id).first()
    client = db.session.get(Client, source_record.entity_id) if source_record else None
    if not client:
        client = Client.query.filter(db.func.upper(Client.id_no) == str(data["id_no"]).upper()).first()
    created = client is None
    if created:
        case_no_base = f"LCMS-{source_id}"[:40]
        case_no = case_no_base
        suffix = 2
        while Client.query.filter_by(case_no=case_no).first():
            ending = f"-{suffix}"
            case_no = f"{case_no_base[:40-len(ending)]}{ending}"
            suffix += 1
        client = Client(case_no=case_no, name=str(data["name"]), status="服務中")
        db.session.add(client)

    managed_by_lcms = created or bool(client.profile and client.profile.source == "照顧服務管理資訊平臺 HTML")
    conflicts: list[str] = []
    for attribute in ("name", "id_no", "phone", "gender", "cms_level", "address"):
        value = data.get(attribute)
        if value:
            current = getattr(client, attribute, None)
            if managed_by_lcms or not current or current == value:
                setattr(client, attribute, value)
            else:
                conflicts.append(attribute)
    if created and data.get("application_date"):
        client.service_start = data["application_date"]
    db.session.flush()

    profile = client.profile or ClientProfile(client_id=client.id)
    if managed_by_lcms or not profile.source:
        profile.source = "照顧服務管理資訊平臺 HTML"
    for attribute in (
        "birth_date", "city", "district", "living_status", "language", "welfare_type",
        "contact_name", "contact_phone", "contact_relation", "caregiver_name", "caregiver_relation",
    ):
        value = data.get(attribute)
        if value:
            current = getattr(profile, attribute, None)
            if managed_by_lcms or not current or current == value:
                setattr(profile, attribute, value)
            else:
                conflicts.append(attribute)
    if data.get("plan_summary"):
        incoming_summary = str(data["plan_summary"])
        if managed_by_lcms or not profile.care_summary or profile.care_summary == incoming_summary:
            profile.care_summary = incoming_summary
        else:
            conflicts.append("care_summary")
    db.session.add(profile)
    try:
        existing_extra = json.loads(setting_value("client-extra", str(client.id), "{}"))
    except (TypeError, json.JSONDecodeError):
        existing_extra = {}
    imported_extra = {key: str(data.get(key) or "").strip() for key, _label in CLIENT_EXTRA_FIELDS if str(data.get(key) or "").strip()}
    for key, value in imported_extra.items():
        if managed_by_lcms or not existing_extra.get(key) or existing_extra.get(key) == value:
            existing_extra[key] = value
        else:
            conflicts.append(key)
    save_setting("client-extra", str(client.id), json.dumps(existing_extra, ensure_ascii=False))

    prior_payload: dict[str, object] = {}
    if source_record:
        try:
            prior_payload = json.loads(source_record.payload or "{}")
        except (TypeError, ValueError):
            prior_payload = {}
    plan = db.session.get(CarePlan, safe_int(str(prior_payload.get("care_plan_id") or "")))
    if not plan or plan.client_id != client.id:
        plan = CarePlan(client_id=client.id, effective_from=data["plan_date"])
    plan.effective_from = data["plan_date"]
    plan.cms_level = str(data.get("cms_level") or client.cms_level or "")
    plan.approved_amount = safe_int(str(data.get("approved_amount") or 0))
    service_lines = [
        f"- {item['code']} {item['name']}" +
        (f"：{item['quantity']:g}{item['unit']}" if item.get("quantity") is not None else "")
        for item in data["services"]
    ]
    plan.content = "\n".join(filter(None, [
        f"來源：照顧服務管理資訊平臺（計畫 {source_id}）",
        str(data.get("subject_summary") or ""),
        "核定服務項目：\n" + "\n".join(service_lines) if service_lines else "",
        str(data.get("plan_summary") or ""),
    ]))
    db.session.add(plan)
    db.session.flush()

    serialized = {
        key: (value.isoformat() if isinstance(value, date) else value)
        for key, value in data.items()
    }
    serialized["care_plan_id"] = plan.id
    if not source_record:
        source_record = ExternalRecord(entity_type="client", entity_id=client.id, source_system="LCMS", source_id=source_id)
    source_record.entity_id = client.id
    source_record.payload = json.dumps(serialized, ensure_ascii=False)
    source_record.synced_at = datetime.utcnow()
    db.session.add(source_record)

    document_title = f"照顧服務管理資訊平臺-{source_id}"
    document = EntityDocument.query.filter_by(entity_type="client", entity_id=client.id, kind="lcms-care-plan", title=document_title).first()
    if not document:
        document = EntityDocument(entity_type="client", entity_id=client.id, kind="lcms-care-plan", title=document_title)
    document.recorded_on = data["plan_date"]
    document.status = "已匯入"
    document.content = str(data.get("subject_summary") or "")
    document.attachment_name = filename
    document.attachment_type = "text/html; charset=utf-8"
    document.attachment_data = payload
    document.created_by = current_user.name
    db.session.add(document)
    data["conflicts"] = sorted(set(conflicts))
    log_action("個案", "匯入照管 HTML", f"{client.name}:{source_id}")
    return client, created, data


def sync_detail_rows(raw):
    """Only import allow-listed rows for a previously linked person, never match by display name."""
    owner = raw.get("entity_type")
    source_id = str(raw.get("source_id",""))
    if owner not in ("client","employee") or not re.fullmatch("[0-9a-fA-F]{24}",source_id):
        raise ValueError("詳細分頁缺少有效來源編號。")
    link = ExternalRecord.query.filter_by(entity_type=owner,source_system="Luna",source_id=source_id).first()
    person = db.session.get(Client if owner=="client" else Employee,link.entity_id) if link else None
    if not person:
        raise ValueError("請一併開啟該人的基本資料或列表，再同步詳細分頁。")
    rows = raw.get("detail_rows")
    if not isinstance(rows,list) or not 0 < len(rows) <= 3000:
        raise ValueError("詳細資料筆數異常。")
    added = 0
    for entry in rows:
        if not isinstance(entry,dict) or not isinstance(entry.get("cells"),list):
            raise ValueError("詳細資料格式不符。")
        cells = entry["cells"]
        if any(not isinstance(v,str) or len(v)>4000 for v in cells):
            raise ValueError("詳細資料欄位不符。")
        kind = entry.get("kind")
        def day(value):
            return date.fromisoformat(value.replace("/","-"))
        if kind=="certificate" and owner=="employee" and len(cells)==8:
            title,begin,end,no,year,minutes,points,notes = cells
            if not title or not (no or begin):
                raise ValueError("證書缺少識別欄位。")
            cert = Certificate.query.filter_by(employee_id=person.id,cert_type=title,cert_no=no,
                                               issued_on=day(begin) if begin else None).first()
            if cert:
                continue
            course = dict(course_year=year,course_minutes=minutes,course_points=points)
            if any(v and not re.fullmatch(r"\d{1,6}(?:\.\d{1,2})?" if k=="course_points" else r"\d{1,6}",v) for k,v in course.items()):
                raise ValueError("證書進修資料格式不符。")
            cert = Certificate(employee_id=person.id,cert_type=title,cert_no=no,issued_on=day(begin) if begin else None,
                               expires_on=day(end) if end else None,notes=notes)
            db.session.add(cert)
            db.session.flush()
            save_setting("certificate-course",str(cert.id),json.dumps(course))
        elif kind=="serviceTime" and owner=="client" and len(cells)==4:
            code,minutes,bound,notes = cells
            item = ServiceItem.query.filter_by(code=code,active=True).first()
            if not item or not minutes.isdigit() or not 1<=int(minutes)<=1440 or bound not in ("是","否"):
                raise ValueError("個人化時間或服務碼無法對應。")
            if PersonalizedServiceTime.query.filter_by(client_id=person.id,service_item_id=item.id).first():
                continue
            db.session.add(PersonalizedServiceTime(client_id=person.id,service_item_id=item.id,
                           minutes=int(minutes),bind_service_time=bound=="是",notes=notes))
        elif owner=="employee" and ((kind=="footprint" and len(cells)==2) or (kind=="measure" and len(cells)==3)):
            label = "footprint" if kind=="footprint" else cells[1]
            if label not in ("footprint","體溫","temperature") or not cells[-1]:
                raise ValueError("不支援此量測類別。")
            value = re.sub(r"\s*°C$","",cells[-1]) if kind=="measure" else cells[-1]
            keys = dict(employee_id=person.id,recorded_on=day(cells[0]),value=value,
                        record_type="temperature" if kind=="measure" else "footprint")
            if HealthRecord.query.filter_by(**keys).first():
                continue
            db.session.add(HealthRecord(**keys))
        elif kind=="tocc":
            fields = (CLIENT_DOCUMENT_FIELDS if owner=="client" else EMPLOYEE_DOCUMENT_FIELDS)["tocc-record"]
            names = [key for key,*_ in fields if key not in ("contact_date","temperature")]
            if len(cells)!=len(names)+2:
                raise ValueError("TOCC欄位不符。")
            values = dict(zip(names,cells[1:-1]))
            keys = dict(entity_type=owner,entity_id=person.id,kind="tocc-record",recorded_on=day(cells[0]))
            payload = dict(fields=values,notes=cells[-1])
            if any(_document_payload(d.content)==payload for d in EntityDocument.query.filter_by(**keys)):
                continue
            db.session.add(EntityDocument(**keys,title="TOCC紀錄",content=json.dumps(payload,ensure_ascii=False),
                                          status="完成",created_by=current_user.name))
        else:
            raise ValueError("未對應的詳細資料類別。")
        added += 1
    return person,added


def sync_renbao_client_record(raw: dict[str, object], source_system: str = "Luna") -> tuple[Client, str]:
    """Upsert one client received from the browser bridge.

    The bridge deliberately sends ordinary dictionaries rather than database
    objects.  Source IDs make repeated clicks idempotent, while local-only
    fields (notes, schedules, documents) are left untouched.
    """
    data = {str(key).strip(): value for key, value in (raw or {}).items()}

    def value(*names: str) -> str:
        for name in names:
            item = data.get(name)
            if item is not None and str(item).strip():
                return str(item).strip()
        return ""

    source_id = value("source_id", "sourceId", "來源編號", "仁寶編號", "case_id", "caseId")
    case_no = value("case_no", "caseNo", "案號")
    name = value("name", "姓名")
    id_no = re.sub(r"\s+", "", value("id_no", "idNo", "身分證字號")).upper()
    if not source_id:
        source_id = case_no or id_no
    if not source_id or not name:
        raise ValueError("同步資料缺少來源編號（或案號）及姓名。")

    external = ExternalRecord.query.filter_by(
        entity_type="client", source_system=source_system, source_id=source_id
    ).first()
    client = db.session.get(Client, external.entity_id) if external else None
    if not client and case_no:
        client = Client.query.filter_by(case_no=case_no).first()
    if client and client.id_no and id_no and client.id_no.upper() != id_no:
        raise ValueError("個案身分證與既有資料不符，未覆蓋。")
    if not client and id_no:
        client = Client.query.filter(db.func.upper(Client.id_no) == id_no).first()
    action = "更新"
    if not client:
        action = "新增"
        generated_case_no = (case_no or f"RENBAO-{source_id}")[:40]
        base_case_no = generated_case_no
        suffix = 2
        while Client.query.filter_by(case_no=generated_case_no).first():
            ending = f"-{suffix}"
            generated_case_no = f"{base_case_no[:40-len(ending)]}{ending}"
            suffix += 1
        client = Client(case_no=generated_case_no, name=name, status="服務中")
        db.session.add(client)
        db.session.flush()

    def assign(attribute: str, *keys: str) -> None:
        item = value(*keys)
        if item:
            setattr(client, attribute, item)

    assign("name", "name", "姓名")
    if case_no:
        client.case_no = case_no[:40]
    if id_no:
        client.id_no = id_no
    assign("gender", "gender", "性別")
    assign("phone", "phone", "電話", "手機")
    assign("cms_level", "cms_level", "cmsLevel", "CMS等級")
    assign("main_supervisor", "main_supervisor", "督導員", "督導")
    assign("deputy_supervisor", "deputy_supervisor", "副督導")
    assign("address", "address", "地址")
    status = value("status", "狀態")
    if status in {"服務中", "暫停", "結案"}:
        client.status = status
    service_start = value("service_start", "serviceStart", "服務開始日期")
    if service_start:
        try:
            client.service_start = parse_date(service_start.replace("/", "-"), client.service_start or date.today())
        except ValueError:
            pass

    profile = client.profile or ClientProfile(client=client)
    for field in ("height","weight","calf_size"):
        number = value(field)
        if number.isdigit() and 0 < int(number) < 1000:
            setattr(profile, field, int(number))
    for field in ("education","disease_history"):
        if value(field):
            setattr(profile, field, value(field))
    profile.ministry_case_no = value("ministry_case_no", "衛福案號") or profile.ministry_case_no
    profile.source = value("source", "來源") or profile.source
    end_text = value("service_end","服務結束日")
    if end_text:
        try:
            profile.service_end = date.fromisoformat(end_text.replace("/", "-"))
        except ValueError:
            pass
    if value("payment_basis","支付基準"):
        save_setting("client-payment-basis", str(client.id), value("payment_basis","支付基準"))
    profile.welfare_type = value("welfare_type", "福利身份別") or profile.welfare_type
    profile.category = value("category", "分類") or profile.category
    profile.city = value("city", "居住縣市") or profile.city
    profile.district = value("district", "居住區域") or profile.district
    profile.village = value("village", "里別") or profile.village
    birth_date = value("birth_date", "birthDate", "生日")
    if birth_date:
        try:
            profile.birth_date = parse_date(birth_date.replace("/", "-"), profile.birth_date)
        except ValueError:
            pass
    db.session.add(profile)
    db.session.flush()

    serialized = {key: (item.isoformat() if isinstance(item, (date, datetime)) else item) for key, item in data.items()}
    if not external:
        external = ExternalRecord(entity_type="client", entity_id=client.id, source_system=source_system, source_id=source_id)
    external.entity_id = client.id
    external.payload = json.dumps(serialized, ensure_ascii=False, default=str)
    external.synced_at = datetime.utcnow()
    db.session.add(external)
    return client, action


def sync_renbao_employee_record(raw: dict[str, object], source_system: str = "Luna") -> tuple[Employee, str]:
    """Upsert one employee received from the Renbao browser bridge.

    Employee rows are kept separate from client rows but use the same
    idempotent source-record mechanism, so repeating a full sync only updates
    existing people and never creates duplicates.
    """
    data = {str(key).strip(): value for key, value in (raw or {}).items()}

    def value(*names: str) -> str:
        for name in names:
            item = data.get(name)
            if item is not None and str(item).strip():
                return str(item).strip()
        return ""

    source_id = value("source_id", "sourceId", "員工編號", "員工代號", "工號", "employee_id", "employeeId", "id")
    code = value("code", "employee_code", "員工代號", "員工編號", "工號")
    name = value("name", "姓名", "員工姓名")
    id_no = re.sub(r"\s+", "", value("id_no", "idNo", "身分證字號", "身份證字號")).upper()
    if not source_id:
        source_id = code or id_no
    if not source_id or not name:
        raise ValueError("同步員工資料缺少來源編號（或工號）及姓名。")

    external = ExternalRecord.query.filter_by(
        entity_type="employee", source_system=source_system, source_id=source_id
    ).first()
    employee = db.session.get(Employee, external.entity_id) if external else None
    if not employee and code:
        employee = Employee.query.filter_by(code=code).first()
    if employee and employee.profile and employee.profile.id_no and id_no and employee.profile.id_no.upper() != id_no:
        raise ValueError("員工身分證與既有資料不符，未覆蓋。")
    if not employee and id_no:
        employee = Employee.query.join(EmployeeProfile).filter(db.func.upper(EmployeeProfile.id_no) == id_no).first()
    action = "更新"
    if not employee:
        action = "新增"
        generated_code = (code or f"RENBAO-{source_id}")[:40]
        base_code = generated_code
        suffix = 2
        while Employee.query.filter_by(code=generated_code).first():
            ending = f"-{suffix}"
            generated_code = f"{base_code[:40-len(ending)]}{ending}"
            suffix += 1
        employee = Employee(code=generated_code, name=name, status="在職")
        db.session.add(employee)
        db.session.flush()

    def assign(attribute: str, *keys: str) -> None:
        item = value(*keys)
        if item:
            setattr(employee, attribute, item)

    if code:
        employee.code = code[:40]
    assign("name", "name", "姓名", "員工姓名")
    assign("gender", "gender", "性別")
    assign("phone", "phone", "電話", "手機", "聯絡電話")
    assign("role", "role", "職稱", "職務", "人員類別")
    assign("category", "category", "類別", "人員分類")
    assign("supervisor", "supervisor", "督導員", "督導", "所屬督導")
    assign("address", "address", "地址", "居住地址")
    status = value("status", "狀態", "在職狀態")
    if status:
        employee.status = "在職" if status in {"啟用", "正常", "在職", "服務中"} else ("離職" if status in {"停用", "離職", "退出"} else status[:20])
    hire_date = value("hire_date", "hireDate", "到職日", "到職日期")
    if hire_date:
        try:
            employee.hire_date = parse_date(hire_date.replace("/", "-"), employee.hire_date)
        except ValueError:
            pass

    profile = employee.profile or EmployeeProfile(employee=employee)
    for field in ("email","home_phone","nationality","job_type"):
        if value(field):
            setattr(profile, field, value(field))
    if value("weekly_hours").isdigit() and 0 < int(value("weekly_hours")) <= 168:
        profile.weekly_hours = int(value("weekly_hours"))
    profile.id_no = id_no or profile.id_no
    profile.city = value("city", "縣市", "居住縣市") or profile.city
    profile.district = value("district", "區域", "鄉鎮市區", "居住區域") or profile.district
    profile.deputy_supervisor = value("deputy_supervisor", "副督導", "代理督導") or profile.deputy_supervisor
    birth_date = value("birth_date", "birthDate", "生日", "出生日期")
    if birth_date:
        try:
            profile.birth_date = parse_date(birth_date.replace("/", "-"), profile.birth_date)
        except ValueError:
            pass
    leave_date = value("leave_date", "leaveDate", "離職日", "離職日期")
    if leave_date:
        try:
            profile.leave_date = parse_date(leave_date.replace("/", "-"), profile.leave_date)
        except ValueError:
            pass
    db.session.add(profile)
    db.session.flush()

    extra = {key: value(key, label) for key, label in EMPLOYEE_EXTRA_FIELDS if value(key, label)}
    if extra:
        existing = _employee_extra(employee.id)
        existing.update(extra)
        save_setting("employee-extra", str(employee.id), json.dumps(existing, ensure_ascii=False))

    serialized = {key: (item.isoformat() if isinstance(item, (date, datetime)) else item) for key, item in data.items()}
    if not external:
        external = ExternalRecord(entity_type="employee", entity_id=employee.id, source_system=source_system, source_id=source_id)
    external.entity_id = employee.id
    external.payload = json.dumps(serialized, ensure_ascii=False, default=str)
    external.synced_at = datetime.utcnow()
    db.session.add(external)
    return employee, action


def seed_data() -> None:
    has_synced_luna = ExternalRecord.query.filter_by(source_system="Luna").first() is not None
    if not Institution.query.first():
        db.session.add(Institution(name="示範機構", tax_id="", phone="", address="", idle_minutes=1440, transfer_minutes=30))

    if not User.query.filter_by(username="admin").first():
        admin = User(username="admin", name="系統管理員", role="管理員")
        admin.set_password(secrets.token_urlsafe(48))
        db.session.add(admin)

    if not has_synced_luna and not Employee.query.first():
        employees = [
            Employee(code="compal001", name="示範員工1", gender="女", phone="", role="督導員", category="督導", supervisor="示範員工1", hourly_rate=260),
            Employee(code="compal002", name="示範員工2", gender="男", phone="", role="居服員", category="居服", supervisor="示範員工1", hourly_rate=220),
            Employee(code="compal003", name="示範員工3", gender="女", phone="", role="居服員", category="居服", supervisor="示範員工1", hourly_rate=210),
        ]
        db.session.add_all(employees)

    if not has_synced_luna and not Client.query.first():
        clients = [
            Client(case_no="C202408001", name="示範個案1", gender="男", id_no="DEMO001", phone="", cms_level="第4級", main_supervisor="示範員工1", service_start=date(2024, 8, 1), address=""),
            Client(case_no="C202408002", name="示範個案2", gender="女", id_no="DEMO002", phone="", cms_level="第5級", main_supervisor="示範員工1", service_start=date(2024, 8, 5), address=""),
            Client(case_no="C202408003", name="示範個案3", gender="男", id_no="DEMO003", phone="", cms_level="第3級", main_supervisor="示範員工1", service_start=date(2024, 8, 10), address=""),
        ]
        db.session.add_all(clients)

    if not ServiceItem.query.first():
        items = [
            ServiceItem(code="BA01", name="基本身體清潔", item_type="補助", unit_minutes=30, price=260),
            ServiceItem(code="BA07", name="協助沐浴及洗頭", item_type="補助", unit_minutes=30, price=325),
            ServiceItem(code="BA13", name="陪同外出", item_type="補助", unit_minutes=30, price=195),
            ServiceItem(code="RA01", name="自費陪伴服務", item_type="自費", unit_minutes=60, price=400),
        ]
        db.session.add_all(items)
    db.session.commit()


    if not has_synced_luna and not CarePlan.query.first():
        for client in Client.query.all():
            db.session.add(CarePlan(client_id=client.id, effective_from=client.service_start, cms_level=client.cms_level, approved_amount=18000, content="依照顧計畫提供居家服務、陪同外出與生活照顧。"))

    if not has_synced_luna and not Schedule.query.first():
        clients = Client.query.all()
        employees = Employee.query.filter_by(role="居服員").all()
        item = ServiceItem.query.filter_by(code="BA01").first()
        today = date.today()
        for idx, client in enumerate(clients):
            db.session.add(Schedule(client_id=client.id, employee_id=employees[idx % len(employees)].id, service_item_id=item.id, service_date=today + timedelta(days=idx), start_time=time(9 + idx, 0), end_time=time(10 + idx, 0), quantity=1, status="尚未執行"))

    if not has_synced_luna and not Message.query.first():
        db.session.add(Message(title="系統公告", body="歡迎使用i 照服示範系統。", message_type="系統公告", recipient="全部", created_by="系統管理員"))

    if not has_synced_luna and not PayrollSetting.query.first():
        db.session.add_all([
            PayrollSetting(name="交通加給", setting_type="加給", amount=500),
            PayrollSetting(name="制服預扣", setting_type="預扣", amount=300),
        ])

    db.session.commit()


CLIENT_DOCUMENT_KINDS = {
    "regular-evaluation": "定期評估表單",
    "care-evaluation": "居服評鑑表單",
    "worker-record": "居服員工作紀錄表",
    "personalized-service-time": "個人化服務時間",
    "medical-recommendation": "醫事意見表",
    "tocc-record": "TOCC紀錄",
    "family-ecology-map": "家系圖／生態圖",
    "lcms-care-plan": "照管平臺原始檔",
}

# 個案分頁的欄位定義。資料仍保存於 EntityDocument.content，採 JSON
# 以兼容既有資料，並讓各分頁具備與仁寶對應的可填寫欄位。
CLIENT_DOCUMENT_FIELDS = {
    "regular-evaluation": [("evaluation_date", "評估日期", "date"), ("evaluator", "評估人員", "text"), ("result", "評估結果", "textarea"), ("care_needs", "照顧需求", "textarea"), ("service_recommendation", "服務建議", "textarea")],
    "care-evaluation": [("evaluation_date", "評鑑日期", "date"), ("evaluator", "評鑑人員", "text"), ("service_quality", "服務品質", "select", ["優良", "良好", "待改善"]), ("attendance", "出勤狀況", "select", ["正常", "需改善"]), ("improvement", "改善事項", "textarea")],
    "worker-record": [("service_date", "服務日期", "date"), ("worker", "居服員", "text"), ("arrival_time", "到宅時間", "time"), ("departure_time", "離宅時間", "time"), ("work_content", "工作內容", "textarea")],
    "personalized-service-time": [("service_code", "服務項目代碼", "text"), ("minutes", "建議分鐘", "number"), ("bind_service_time", "綁定服務時間", "select", ["是", "否"]), ("notes", "備註", "textarea")],
    "medical-recommendation": [("medical_date", "醫療日期", "date"), ("provider", "醫事人員", "text"), ("recommendation", "醫事建議", "textarea"), ("follow_up_date", "回覆期限", "date")],
    "tocc-record": [
        ("survey_date", "問卷日期", "date"), ("symptoms", "一、類流感(COVID-19)症狀", "textarea"),
        ("vaccination", "疫苗接種紀錄", "textarea"), ("travel_history", "二、您或同住家人的旅遊史", "textarea"),
        ("occupation_history", "三、您或同住家人的職業別", "textarea"), ("contact_history", "四、接觸史", "textarea"),
        ("cluster", "五、近一個月內群聚史", "textarea"), ("exposure", "六、您今日是否有確診或接受篩檢", "textarea"),
        ("previous_symptoms", "七、個案是否(前一日)有疑似症狀", "textarea"),
        ("previous_contact", "八、個案是否(前一日)有確診或接受篩檢", "textarea"),
        ("contact_date", "接觸日期", "date"), ("temperature", "體溫", "number"),
    ],
}

EMPLOYEE_DOCUMENT_KINDS = {
    "tocc-record": "TOCC紀錄",
    "performance-review": "照服員考核表單",
    "footprint": "足跡紀錄",
}

EMPLOYEE_DOCUMENT_FIELDS = {
    "tocc-record": CLIENT_DOCUMENT_FIELDS["tocc-record"],
    "performance-review": [("review_date", "考核日期", "date"), ("reviewer", "考核人員", "text"), ("score", "考核分數", "number"), ("result", "考核結果", "textarea"), ("improvement", "改善建議", "textarea")],
    "footprint": [("recorded_on", "紀錄日期", "date"), ("location", "位置", "text"), ("latitude", "緯度", "number"), ("longitude", "經度", "number"), ("notes", "足跡備註", "textarea")],
}


CLIENT_DOCUMENT_FIELDS["tocc-record"] = [
    ("schedule_date","排班日期","date"), ("schedule_time","排班時間","text"), ("worker","居服員","text"),
    *[field for field in EMPLOYEE_DOCUMENT_FIELDS["tocc-record"]
      if field[0] not in ("exposure","previous_symptoms","previous_contact","survey_date")],
]

TOCC_OPTIONS = {
    "symptoms": ["無","最近14日突然有發燒(>= 38度C) (必須符合)","咳嗽","流鼻水","鼻塞","喉嚨痛","肌肉痠痛","頭痛","極度疲倦感","呼吸困難","嗅味覺異常"],
    "vaccination": ["無","有"],
    "travel_history": ["無","疫情熱點區域","其他國家"],
    "occupation_history": ["無","醫事機構工作者","禽畜販賣業者","航空服務業工作者","交通運輸業","旅遊業","其他"],
    "contact_history": ["無","發燒或類流感症狀的患者接觸","禽鳥類接觸如雞、鴨等","畜類接觸：如豬、狗、貓等","嚴重特殊傳染性肺炎個案個案有相當接觸","其他"],
    "cluster": ["無","家人","同事","朋友","其他","居家隔離","居家檢疫","自主健康管理"],
    "exposure": ["無","有"], "previous_symptoms": ["無","有"], "previous_contact": ["無","有"],
}


def tocc_values(form_fields):
    values = {}
    for key, label, _ in form_fields:
        parts = [v.strip() for v in request.form.getlist(key) if v.strip()]
        if "無" in parts and len(parts)>1:
            raise ValueError(f"{label}：「無」不可與其他選項同時選取。")
        if key in ("exposure","previous_symptoms","previous_contact") and not parts and request.form.get("questionnaire"):
            raise ValueError(f"請填寫{label}。")
        values[key] = "、".join(parts)
    if "doses_present" in request.form:
        doses = []
        for i in range(1,6):
            day = request.form.get(f"dose_date_{i}","")
            brand = request.form.get(f"dose_brand_{i}","").strip()
            refused = f"dose_refused_{i}" in request.form
            if refused and (day or brand):
                raise ValueError(f"第{i}劑不能同時拒絕接種與填寫接種資料。")
            if day:
                date.fromisoformat(day)
            if day or brand or refused:
                doses.append(f"第{i}劑：" + ("拒絕接種" if refused else f"{day} {brand}".strip()))
            values[f"dose_date_{i}"] = day
            values[f"dose_brand_{i}"] = brand
            values[f"dose_refused_{i}"] = refused
        if doses:
            values["vaccination_answer"] = values["vaccination"]
            values["vaccination"] = "、".join(filter(None,[values["vaccination"],*doses]))
    return values


def tocc_view(person, entity_type, rows, edit_row, form_fields):
    client = entity_type == "client"
    columns = [("recorded_on","填表日期")]
    columns.extend((key,label) for key,label,_ in form_fields if key not in ("contact_date","temperature"))
    columns.append(("notes","六、備註" if client else "九、備註"))
    prepared = []
    for row in rows:
        payload = _document_payload(row.content)
        values = dict(payload["fields"], recorded_on=row.recorded_on.isoformat(), notes=payload["notes"])
        if any(request.args.get(key,"").strip().casefold() not in str(values.get(key,"")).casefold() for key,_ in columns):
            continue
        prepared.append((row,values))
    sort = request.args.get("sort")
    if sort in dict(columns):
        prepared.sort(key=lambda pair:pair[1].get(sort,""),reverse=request.args.get("dir")=="desc")
    if request.args.get("export")=="xlsx":
        data = [[label for _,label in columns]]
        data.extend([values.get(key,"") for key,_ in columns] for row,values in prepared)
        return send_file(io.BytesIO(xlsx_bytes_from_tables([("TOCC紀錄",data)])),
                         download_name="TOCC紀錄.xlsx", as_attachment=True)
    previous = rows[0] if rows and request.args.get("copy") else edit_row
    return render_template("tocc.html", entity=person, entity_type=entity_type, columns=columns,
        prepared=prepared, edit_row=edit_row, options=TOCC_OPTIONS, fields=form_fields,
        payload=_document_payload(previous.content if previous else ""),
        today=date.today().isoformat(), has_previous=bool(rows),
        client_options=Client.query.order_by(Client.name).all() if client else [])


def register_routes(app: Flask) -> None:
    @app.cli.command("init-db")
    def init_db_command() -> None:
        db.drop_all()
        db.create_all()
        seed_data()
        print("Initialized demo data. Run flask --app app set-password admin to set the initial password.")

    @app.cli.command("set-password")
    @click.argument("username")
    @click.password_option(confirmation_prompt=True)
    def set_password_command(username: str, password: str) -> None:
        """Set a local user's password without exposing it in shell history."""
        user = User.query.filter_by(username=username).first()
        if user is None:
            raise click.ClickException(f"User '{username}' was not found.")
        user.set_password(password)
        db.session.commit()
        click.echo(f"Password updated for {username}.")

    @app.route("/")
    def home():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))
        return redirect(url_for("login"))

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            user = User.query.filter_by(username=request.form.get("username", "").strip()).first()
            if user and user.active and user.check_password(request.form.get("password", "")):
                login_user(user)
                log_action("登入", "登入系統", user.username)
                db.session.commit()
                return redirect(url_for("dashboard"))
            flash("帳號或密碼錯誤。", "error")
        return render_template("login.html")

    @app.post("/logout")
    @login_required
    def logout():
        logout_user()
        return redirect(url_for("login"))

    @app.route("/dashboard")
    @login_required
    def dashboard():
        updated_at = datetime.utcnow() + timedelta(hours=8)
        today = updated_at.date()
        month_key = today.strftime("%Y-%m")
        today_schedules = Schedule.query.filter_by(service_date=today).all()
        today_records = ServiceRecord.query.filter_by(service_date=today).all()
        completed_schedule_ids = {row.schedule_id for row in today_records if row.schedule_id}
        scheduled_employee_ids = {row.employee_id for row in today_schedules}
        scheduled_client_ids = {row.client_id for row in today_schedules}
        client_leave_ids = {row.client_id for row in today_schedules if row.status in ("案主請假", "請假")}
        located_employee_ids = {value for value, in db.session.query(EmployeeProfile.employee_id).filter(EmployeeProfile.employee_id.in_(scheduled_employee_ids), EmployeeProfile.latitude.isnot(None), EmployeeProfile.longitude.isnot(None)).all()} if scheduled_employee_ids else set()
        month_statuses = ClientStatusHistory.query.filter(db.func.strftime("%Y-%m", ClientStatusHistory.start_date) == month_key).all()
        active_workers = Employee.query.filter(Employee.status == "在職", Employee.role.contains("居服員")).count()
        employee_temperature_rows = HealthRecord.query.filter(
            HealthRecord.record_type == "temperature",
            HealthRecord.recorded_on == today,
            HealthRecord.employee_id.isnot(None),
        ).all()
        measured_employee_ids = {row.employee_id for row in employee_temperature_rows}
        schedule_by_id = {row.id: row for row in today_schedules}
        under_hours = 0
        over_hours = 0
        for record in today_records:
            schedule = schedule_by_id.get(record.schedule_id)
            if not schedule:
                continue
            scheduled_minutes = max(0, int((datetime.combine(today, schedule.end_time) - datetime.combine(today, schedule.start_time)).total_seconds() // 60))
            if record.minutes + 5 < scheduled_minutes:
                under_hours += 1
            elif record.minutes > scheduled_minutes + 5:
                over_hours += 1
        completed_count = len(completed_schedule_ids) + sum(1 for row in today_records if not row.schedule_id)
        stats = {
            "clients": Client.query.filter_by(status="服務中").count(),
            "employees": active_workers,
            "today_schedules": len(today_schedules),
            "today_completed": completed_count,
            "pending": Schedule.query.filter(Schedule.status.in_(["尚未執行", "請假申請中", "居服員請假無代"])).count(),
            "month_new": Client.query.filter(db.func.strftime("%Y-%m", Client.service_start) == month_key).count(),
            # These two cards describe transitions in the current month.  A
            # legitimate zero must stay zero instead of falling back to the
            # lifetime number of inactive clients.
            "paused": len({row.client_id for row in month_statuses if row.status == "暫停"}),
            "closed": len({row.client_id for row in month_statuses if row.status == "結案"}),
            "planned_revenue": sum(sum(item.quantity * item.service_item.price for item in row.service_items) if row.service_items else row.quantity * row.service_item.price for row in today_schedules),
            "actual_revenue": sum(r.quantity * r.service_item.price for r in today_records),
            "attendance": Attendance.query.filter_by(work_date=today).count(),
            "leave": LeaveRecord.query.filter(LeaveRecord.start_date <= today, LeaveRecord.end_date >= today, LeaveRecord.status.in_(["已核准", "同意休假"])).count(),
            "temperature_normal": len({row.employee_id for row in employee_temperature_rows if row.status == "正常"}),
            "temperature_abnormal": len({row.employee_id for row in employee_temperature_rows if row.status == "異常"}),
            "temperature_missing": max(len(scheduled_employee_ids - measured_employee_ids), 0),
            "today_active_clients": len(scheduled_client_ids - client_leave_ids),
            "client_leave": len(client_leave_ids),
            "client_paused": Client.query.filter_by(status="暫停").count(),
            "offline_clocking": Attendance.query.filter_by(work_date=today, clock_in=None).count(),
            "missing_location": len(scheduled_employee_ids - located_employee_ids),
            "not_clocked": sum(1 for row in today_schedules if row.id not in completed_schedule_ids),
            "under_hours": under_hours,
            "over_hours": over_hours,
            "service_missed": sum(1 for row in today_schedules if row.status in ("服務未遇", "服務未遇(新制)")),
            "service_notes": sum(1 for row in today_records if (row.notes or "").strip()),
            "complaints": FormRecord.query.filter(FormRecord.filled_on==today,
                FormRecord.form_type.in_(["申訴表","意見反應暨申訴單"]),
                ~FormRecord.status.in_(["草稿","作廢","取消"])).count(),
        }
        stats["completion_rate"] = round(stats["today_completed"] / stats["today_schedules"] * 100, 1) if stats["today_schedules"] else 0
        def pie_gradient(values: list[int], colors: list[str]) -> str:
            total = sum(values)
            if total <= 0:
                return "conic-gradient(#e6e6e6 0 100%)"
            cursor = 0.0
            segments = []
            for value, color in zip(values, colors):
                end = cursor + value / total * 100
                segments.append(f"{color} {cursor:.2f}% {end:.2f}%")
                cursor = end
            return "conic-gradient(" + ",".join(segments) + ")"
        temperature_gradient = pie_gradient(
            [stats["temperature_normal"], stats["temperature_abnormal"], stats["temperature_missing"]],
            ["#c9f59d", "#fff1a8", "#efaea4"],
        )
        anomaly_items = [
            ("離線打卡", stats["offline_clocking"], "#e3f1dc"), ("未打卡", stats["not_clocked"], "#fcf0b6"),
            ("無定位", stats["missing_location"], "#efaea4"), ("申訴事件", stats["complaints"], "#b9a0e8"),
            ("量測異常", stats["temperature_abnormal"], "#83d6d2"), ("時數不足", stats["under_hours"], "#a8d2ef"),
            ("時數超時", stats["over_hours"], "#f6c18b"), ("服務未遇", stats["service_missed"], "#d7a6ca"),
            ("服務備註", stats["service_notes"], "#b7b7b7"),
        ]
        anomaly_gradient = pie_gradient([item[1] for item in anomaly_items], [item[2] for item in anomaly_items])
        due_visits = VisitRecord.query.filter(VisitRecord.next_review_on.isnot(None), VisitRecord.next_review_on <= today + timedelta(days=30)).order_by(VisitRecord.next_review_on, VisitRecord.id).all()
        expired_certificates = Certificate.query.filter(Certificate.expires_on.isnot(None), Certificate.expires_on <= today + timedelta(days=30)).order_by(Certificate.expires_on, Certificate.id).all()
        return render_template("dashboard.html", stats=stats, due_visits=due_visits, expired_certificates=expired_certificates, today=today, updated_at=updated_at, temperature_gradient=temperature_gradient, anomaly_gradient=anomaly_gradient, anomaly_legend=[{"label": item[0], "color": item[2]} for item in anomaly_items])

    @app.route("/clients")
    @login_required
    def clients():
        q = request.args.get("q", "").strip()
        case_no = request.args.get("case_no", "").strip()
        ministry_case_no = request.args.get("ministry_case_no", "").strip()
        name = request.args.get("name", "").strip()
        id_no = request.args.get("id_no", "").strip()
        phone = request.args.get("phone", "").strip()
        status = request.args.get("status", "服務中")
        gender = request.args.get("gender", "")
        welfare_type = request.args.get("welfare_type", "")
        cms_level = request.args.get("cms_level", "")
        supervisor = request.args.get("supervisor", "")
        deputy_supervisor = request.args.get("deputy_supervisor", "")
        main_worker_id = safe_int(request.args.get("main_worker_id"))
        city = request.args.get("city", "").strip()
        district = request.args.get("district", "").strip()
        village = request.args.get("village", "").strip()
        category = request.args.get("category", "").strip()
        source = request.args.get("source", "").strip()
        age_from = safe_int(request.args.get("age_from"))
        age_to = safe_int(request.args.get("age_to"))
        service_start_from = parse_date(request.args.get("service_start_from"))
        service_start_to = parse_date(request.args.get("service_start_to"))
        service_end_from = parse_date(request.args.get("service_end_from"))
        service_end_to = parse_date(request.args.get("service_end_to"))
        mine = request.args.get("mine") == "1"
        query = Client.query.outerjoin(ClientProfile)
        if q:
            query = query.filter(db.or_(Client.name.contains(q), Client.case_no.contains(q), Client.id_no.contains(q), Client.phone.contains(q), ClientProfile.ministry_case_no.contains(q), ClientProfile.district.contains(q), ClientProfile.village.contains(q)))
        if case_no:
            query = query.filter(Client.case_no.contains(case_no))
        if ministry_case_no:
            query = query.filter(ClientProfile.ministry_case_no.contains(ministry_case_no))
        if name:
            query = query.filter(Client.name.contains(name))
        if id_no:
            query = query.filter(Client.id_no.contains(id_no))
        if phone:
            query = query.filter(Client.phone.contains(phone))
        if status and status != "全部":
            query = query.filter(Client.status == status)
        if gender:
            query = query.filter(Client.gender.in_({"男性": ["男性", "男"], "女性": ["女性", "女"]}.get(gender, [gender])))
        if welfare_type:
            query = query.filter(ClientProfile.welfare_type == welfare_type)
        if cms_level:
            query = query.filter(Client.cms_level == cms_level)
        if supervisor:
            query = query.filter(Client.main_supervisor.contains(supervisor))
        if deputy_supervisor:
            query = query.filter(Client.deputy_supervisor.contains(deputy_supervisor))
        if main_worker_id:
            query = query.filter(Client.id.in_(db.session.query(Schedule.client_id).filter(Schedule.employee_id == main_worker_id)))
        if city:
            query = query.filter(db.or_(ClientProfile.city.contains(city), Client.address.contains(city)))
        if district:
            query = query.filter(ClientProfile.district.contains(district))
        if village:
            query = query.filter(ClientProfile.village.contains(village))
        if category:
            query = query.filter(ClientProfile.category.contains(category))
        if source:
            query = query.filter(ClientProfile.source.contains(source))
        filter_today = date.today()
        if age_from:
            query = query.filter(ClientProfile.birth_date <= date(filter_today.year - age_from, filter_today.month, filter_today.day))
        if age_to:
            oldest_allowed = date(filter_today.year - age_to - 1, filter_today.month, filter_today.day) + timedelta(days=1)
            query = query.filter(ClientProfile.birth_date >= oldest_allowed)
        if service_start_from:
            query = query.filter(Client.service_start >= service_start_from)
        if service_start_to:
            query = query.filter(Client.service_start <= service_start_to)
        if service_end_from:
            query = query.filter(ClientProfile.service_end >= service_end_from)
        if service_end_to:
            query = query.filter(ClientProfile.service_end <= service_end_to)
        if mine:
            query = query.filter(db.or_(Client.main_supervisor == current_user.name, Client.deputy_supervisor == current_user.name))
        page = max(1, safe_int(request.args.get("page"), 1))
        per_page = safe_int(request.args.get("per_page"), 50)
        per_page = per_page if per_page in (10, 25, 50, 100) else 50
        sort_key = request.args.get("sort", "case_no")
        direction = request.args.get("direction", "asc")
        sort_columns = {
            "case_no": Client.case_no,
            "name": Client.name,
            "status": Client.status,
            "service_start": Client.service_start,
            "cms_level": Client.cms_level,
            "supervisor": Client.main_supervisor,
        }
        sort_column = sort_columns.get(sort_key, Client.case_no)
        order = sort_column.desc() if direction == "desc" else sort_column.asc()
        pagination = query.order_by(order, Client.id.asc()).paginate(page=page, per_page=per_page, error_out=False)
        page_args = request.args.to_dict()
        prev_url = url_for("clients", **{**page_args, "page": pagination.prev_num}) if pagination.has_prev else ""
        next_url = url_for("clients", **{**page_args, "page": pagination.next_num}) if pagination.has_next else ""
        labels = {
            "q": "關鍵字", "case_no": "案號", "ministry_case_no": "衛福案號", "name": "姓名",
            "id_no": "身分證", "phone": "電話", "status": "狀態", "gender": "性別",
            "welfare_type": "福利身份", "cms_level": "CMS", "supervisor": "督導員",
            "deputy_supervisor": "副督導", "main_worker_id": "主責居服員", "city": "居住縣市", "district": "居住區域", "village": "里別",
            "category": "分類", "source": "來源", "age_from": "最小年齡", "age_to": "最大年齡",
            "service_start_from": "服務開始日（起）", "service_start_to": "服務開始日（迄）",
            "service_end_from": "服務結束日（起）", "service_end_to": "服務結束日（迄）", "mine": "督導所屬",
        }
        active_filters = []
        for key, label in labels.items():
            value = request.args.get(key, "")
            if value:
                remaining = request.args.to_dict()
                remaining.pop(key, None)
                remaining.pop("page", None)
                active_filters.append({"label": label, "value": "是" if key == "mine" else value, "url": url_for("clients", **remaining)})
        status_counts = {
            "全部": Client.query.count(),
            "服務中": Client.query.filter_by(status="服務中").count(),
            "暫停": Client.query.filter_by(status="暫停").count(),
            "結案": Client.query.filter_by(status="結案").count(),
        }
        sort_urls = {}
        for key in sort_columns:
            sort_args = request.args.to_dict()
            sort_args.update({"sort": key, "direction": "desc" if sort_key == key and direction == "asc" else "asc", "page": 1})
            sort_urls[key] = url_for("clients", **sort_args)
        main_workers = {}
        page_client_ids = [client.id for client in pagination.items]
        if page_client_ids:
            for schedule in Schedule.query.filter(Schedule.client_id.in_(page_client_ids)).order_by(
                Schedule.client_id, Schedule.service_date.desc(), Schedule.start_time.desc(), Schedule.id.desc()
            ).all():
                main_workers.setdefault(schedule.client_id, schedule.employee)
        payment_basis = {
            safe_int(row.key): row.value
            for row in AppSetting.query.filter(
                AppSetting.section == "client-payment-basis",
                AppSetting.key.in_([str(item_id) for item_id in page_client_ids]),
            ).all()
        }
        return render_template(
            "clients.html", clients=pagination.items, pagination=pagination, q=q,
            filters=request.args, per_page=per_page, today=date.today(), prev_url=prev_url,
            next_url=next_url, supervisors=active_supervisor_names(), active_filters=active_filters,
            status_counts=status_counts, sort_key=sort_key, direction=direction, sort_urls=sort_urls,
            worker_options=Employee.query.filter(Employee.status == "在職", Employee.role.contains("居服員")).order_by(Employee.name).all(),
            main_workers=main_workers, payment_basis=payment_basis, import_open=request.args.get("import") == "1",
        )

    @app.post("/clients/bulk-supervisor")
    @login_required
    def clients_bulk_supervisor():
        ids = [safe_int(value) for value in request.form.getlist("selected") if safe_int(value)]
        supervisor = request.form.get("main_supervisor", "").strip()
        if not ids:
            flash("請先勾選至少一位個案。", "error")
        elif supervisor not in active_supervisor_names():
            flash("請從在職督導員清單中選擇主責督導。", "error")
        else:
            updated = Client.query.filter(Client.id.in_(ids)).update({Client.main_supervisor: supervisor}, synchronize_session=False)
            log_action("個案", "批次主責設定", f"{updated}筆 → {supervisor}")
            db.session.commit()
            flash(f"已更新 {updated} 位個案的主責督導。", "success")
        return redirect(url_for("clients"))

    @app.post("/clients/bulk-status")
    @login_required
    def clients_bulk_status():
        ids = [safe_int(value) for value in request.form.getlist("selected") if safe_int(value)]
        next_status = request.form.get("status", "").strip()
        status_start = parse_date(request.form.get("start_date"), date.today())
        reason = request.form.get("reason", "").strip()
        notes = request.form.get("notes", "").strip()
        if not ids:
            flash("請先勾選至少一位個案。", "error")
            return redirect(url_for("clients"))
        if next_status == "結案" and current_user.role != "管理員":
            flash("批次結案限管理員操作。", "error")
            return redirect(url_for("clients"))
        selected_clients = Client.query.filter(Client.id.in_(ids)).all()
        if next_status == "服務中" and current_user.role != "管理員" and any(client.status == "結案" for client in selected_clients):
            flash("所選資料包含已結案個案；重新啟用已結案個案限管理員操作。", "error")
            return redirect(url_for("clients"))
        changed = 0
        for client in selected_clients:
            if apply_client_status(client, next_status, status_start, reason=reason, notes=notes):
                changed += 1
        log_action("個案", "批次狀態變更", f"{changed}筆 → {next_status}")
        db.session.commit()
        flash(f"已將 {changed} 位個案設為「{next_status}」；原本已是相同狀態者未重複建立紀錄。", "success")
        return redirect(url_for("clients"))

    @app.route("/clients/template.csv")
    @login_required
    def clients_template():
        return csv_response("client-import-template.csv", ["案號","衛福案號","姓名","身分證字號","性別","福利身份別","CMS等級","生日","電話","督導員","服務開始日期","狀態","居住縣市","居住區域","里別","分類","來源","地址","支付基準"], [])

    @app.get("/clients/template.xlsx")
    @login_required
    def clients_template_xlsx():
        return xlsx_response_from_csv_response(clients_template(), "client-import-template.xlsx")

    @app.post("/clients/import")
    @login_required
    def clients_import():
        upload = request.files.get("file")
        if not upload or not upload.filename:
            flash("請選擇 CSV 或 HTML 檔案。", "error")
            return redirect(url_for("clients"))
        filename = upload.filename.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
        payload = upload.read()
        extension = Path(filename).suffix.lower()
        if extension in {".html", ".htm"}:
            client, created, data = import_lcms_client(payload, filename)
            db.session.commit()
            result = "新增" if created else "更新"
            service_count = len(data["services"])
            conflicts = data.get("conflicts") or []
            message = f"HTML 匯入完成：已{result}個案「{client.name}」，並讀入 CMS 等級、照顧計畫及 {service_count} 項服務項目。"
            if conflicts:
                message += f" 為避免覆蓋人工維護資料，另保留了 {len(conflicts)} 個既有欄位。"
            flash(message, "success")
            return redirect(url_for("client_detail", item_id=client.id, tab="plan"))
        if extension != ".csv":
            raise ValueError("僅支援照顧服務管理資訊平臺 HTML，或本系統的 CSV 範本。")
        text = decode_csv_upload(payload)
        reader = csv.DictReader(io.StringIO(text))
        headers = {str(value or "").strip() for value in (reader.fieldnames or [])}
        missing_headers = [value for value in ("案號", "姓名") if value not in headers]
        if missing_headers:
            raise ValueError(f"CSV 缺少必要欄位：{'、'.join(missing_headers)}。請使用系統範本。")
        created = 0
        duplicates = 0
        invalid = 0
        for data in reader:
            data = {
                str(key or "").strip(): ("、".join(value) if isinstance(value, list) else str(value or "")).strip()
                for key, value in data.items()
            }
            case_no = (data.get("案號") or "").strip()
            name = (data.get("姓名") or "").strip()
            if not case_no or not name:
                invalid += 1
                continue
            id_no = re.sub(r"\s+", "", data.get("身分證字號", "")).upper()
            if Client.query.filter_by(case_no=case_no).first() or (id_no and Client.query.filter(db.func.upper(Client.id_no) == id_no).first()):
                duplicates += 1
                continue
            imported_status = data.get("狀態", "服務中") or "服務中"
            if imported_status not in {"服務中", "暫停", "結案"}:
                invalid += 1
                continue
            row = Client(case_no=case_no, name=name, id_no=id_no, gender=data.get("性別", ""), phone=data.get("電話", ""), cms_level=data.get("CMS等級", ""), main_supervisor=data.get("督導員", ""), service_start=parse_date(data.get("服務開始日期"), date.today()), status=imported_status, address=data.get("地址", ""))
            db.session.add(row)
            db.session.flush()
            db.session.add(ClientProfile(client_id=row.id, ministry_case_no=data.get("衛福案號", ""), welfare_type=data.get("福利身份別", ""), birth_date=parse_date(data.get("生日")), city=data.get("居住縣市", ""), district=data.get("居住區域", ""), village=data.get("里別", ""), category=data.get("分類", ""), source=data.get("來源", "")))
            save_setting("client-payment-basis", str(row.id), data.get("支付基準", "一般價") or "一般價")
            db.session.add(ClientStatusHistory(client_id=row.id, status=imported_status, start_date=row.service_start, reason="CSV 匯入", notes="建立個案時自動產生。"))
            created += 1
        log_action("個案", "匯入", f"{created}筆")
        db.session.commit()
        detail = f"匯入完成，共新增 {created} 筆個案"
        if duplicates:
            detail += f"；略過 {duplicates} 筆重複案號或身分證字號"
        if invalid:
            detail += f"；略過 {invalid} 筆缺少案號或姓名的資料"
        flash(detail + "。", "success" if created else "error")
        return redirect(url_for("clients"))

    @app.get("/sync/renbao")
    @login_required
    def renbao_sync():
        latest = RenbaoSyncLog.query.order_by(RenbaoSyncLog.id.desc()).first()
        return render_template("renbao_sync.html", latest_sync=latest, local_offset=timedelta(hours=8), sync_result=None)

    @app.get("/sync/renbao/extension.zip")
    @login_required
    def renbao_extension():
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
            for filename in ("manifest.json", "popup.html", "popup.js", "content-script.js", "service-worker.js"):
                bundle.write(BASE_DIR / "renbao-sync-extension" / filename, arcname=filename)
        archive.seek(0)
        return send_file(archive, as_attachment=True, download_name="renbao-sync-extension.zip")

    @app.post("/sync/renbao/import")
    @login_required
    def renbao_sync_import():
        """Receive records from the i照護仁寶同步助手 browser extension."""
        started = datetime.utcnow()
        log = RenbaoSyncLog(source_system="Luna", status="處理中", started_at=started)
        db.session.add(log)
        db.session.flush()
        created = updated = skipped = errors = 0
        detail_rows: list[dict[str, object]] = []
        try:
            if request.is_json:
                body = request.get_json(silent=True) or {}
            else:
                payload = request.form.get("payload", "").strip()
                if not payload:
                    raise ValueError("同步內容必須是 records 陣列。")
                try:
                    body = json.loads(payload)
                except json.JSONDecodeError as error:
                    raise ValueError("同步資料格式不是有效的 JSON。") from error
            records = body.get("records") if isinstance(body, dict) else body
            if not isinstance(records, list):
                raise ValueError("同步內容必須是 records 陣列。")
            failed_people = set()
            ordered = sorted(enumerate(records,1),key=lambda pair:isinstance(pair[1],dict) and "detail_rows" in pair[1])
            for index, raw in ordered:
                try:
                    if not isinstance(raw, dict):
                        raise ValueError("資料列格式錯誤。")
                    entity_type = str(raw.get("entity_type") or raw.get("entityType") or body.get("entity_type") or body.get("entityType") or "client").lower() if isinstance(body, dict) else "client"
                    feature = "employees" if entity_type in {"employee", "staff", "員工"} else "clients"
                    if not role_can(current_user.role, feature):
                        raise ValueError("沒有此類資料的同步權限。")
                    if "detail_rows" in raw:
                        if (entity_type,str(raw.get("source_id"))) in failed_people:
                            raise ValueError("基本資料核對失敗，已略過此人明細。")
                        with db.session.begin_nested():
                            entity, count = sync_detail_rows(raw)
                        created += count
                        skipped += len(raw["detail_rows"]) - count
                        detail_rows.append({"row":index,"entity_type":entity_type,"id":entity.id,"action":f"新增明細 {count} 筆"})
                        continue
                    if feature == "employees":
                        entity, action = sync_renbao_employee_record(raw, "Luna")
                    else:
                        entity, action = sync_renbao_client_record(raw, "Luna")
                    if action == "新增":
                        created += 1
                    else:
                        updated += 1
                    detail_rows.append({"row": index, "entity_type": entity_type, "action": action, "name": entity.name, "id": entity.id})
                except (TypeError, ValueError) as error:
                    if isinstance(raw,dict) and "detail_rows" not in raw:
                        failed_people.add((entity_type,str(raw.get("source_id"))))
                    errors += 1
                    detail_rows.append({"row": index, "action": "失敗", "error": str(error)})
            db.session.commit()
            log.status = "完成" if not errors else "部分完成"
        except Exception:
            db.session.rollback()
            created = updated = 0
            detail_rows.clear()
            log = db.session.get(RenbaoSyncLog, log.id) or log
            log.status = "失敗"
            errors += 1
            detail_rows.append({"action": "失敗", "error": "同步未完成，資料已回復。"})
            db.session.add(log)
            db.session.commit()
            raise
        finally:
            log.finished_at = datetime.utcnow()
            log.created_count = created
            log.updated_count = updated
            log.skipped_count = skipped
            log.error_count = errors
            log.details = json.dumps(detail_rows, ensure_ascii=False, default=str)
            db.session.add(log)
            db.session.commit()

        log_action("仁寶同步", "同步資料", f"新增{created}、更新{updated}、失敗{errors}")
        db.session.commit()
        if request.is_json or request.accept_mimetypes.best == "application/json":
            return jsonify({"ok": errors == 0, "created": created, "updated": updated, "skipped": skipped, "errors": errors, "details": detail_rows})
        return render_template("renbao_sync.html", latest_sync=log, local_offset=timedelta(hours=8), sync_result={"created": created, "updated": updated, "skipped": skipped, "errors": errors, "details": detail_rows})

    @app.route("/clients/new", methods=["GET", "POST"])
    @app.route("/clients/<int:item_id>/edit", methods=["GET", "POST"])
    @login_required
    def client_form(item_id: Optional[int] = None):
        client = db.get_or_404(Client, item_id) if item_id else Client(service_start=date.today(), status="服務中")
        profile = client.profile if item_id and client.profile else ClientProfile()
        payment_basis = setting_value("client-payment-basis", str(item_id), "一般價") if item_id else "一般價"
        try:
            extra = json.loads(setting_value("client-extra", str(item_id), "{}")) if item_id else {}
        except (TypeError, json.JSONDecodeError):
            extra = {}
        if request.method == "POST":
            before = detail_snapshot(client, profile) if item_id else {}
            case_no = request.form.get("case_no", "").strip()
            name = request.form.get("name", "").strip()
            id_no = re.sub(r"\s+", "", request.form.get("id_no", "")).upper()
            errors: list[str] = []
            if not case_no:
                errors.append("請填寫案號。")
            if not name:
                errors.append("請填寫姓名。")
            duplicate = Client.query.filter(Client.case_no == case_no)
            if item_id:
                duplicate = duplicate.filter(Client.id != item_id)
            if duplicate.first():
                errors.append(f"案號「{case_no}」已存在，請使用不同案號。")
            if id_no:
                duplicate_id = Client.query.filter(db.func.upper(Client.id_no) == id_no)
                if item_id:
                    duplicate_id = duplicate_id.filter(Client.id != item_id)
                if duplicate_id.first():
                    errors.append(f"身分證字號「{id_no}」已有個案使用，請先確認是否重複建案。")
            service_start = parse_date(request.form.get("service_start"), date.today())
            latitude = safe_float(request.form.get("latitude"))
            longitude = safe_float(request.form.get("longitude"))
            try:
                require_coordinates(latitude, longitude)
            except ValueError as error:
                errors.append(str(error))
            if errors:
                return render_template(
                    "client_form.html", client=client, profile=profile,
                    supervisors=active_supervisor_names(), form_errors=errors, payment_basis=request.form.get("payment_basis", payment_basis), extra=extra, extra_fields=CLIENT_EXTRA_FIELDS,
                ), 400
            client.case_no = case_no
            client.name = name
            client.gender = request.form.get("gender", "")
            client.id_no = id_no
            client.phone = request.form.get("phone", "")
            client.cms_level = request.form.get("cms_level", "")
            client.disability = request.form.get("disability", "")
            client.main_supervisor = request.form.get("main_supervisor", "")
            client.deputy_supervisor = request.form.get("deputy_supervisor", "")
            client.service_start = service_start
            if not item_id:
                client.status = "服務中"
            client.address = request.form.get("address", "")
            client.notes = request.form.get("notes", "")
            db.session.add(client)
            db.session.flush()
            profile.client_id = client.id
            profile.welfare_type = request.form.get("welfare_type", "")
            profile.ministry_case_no = request.form.get("ministry_case_no", "")
            profile.birth_date = parse_date(request.form.get("birth_date"))
            profile.height = safe_int(request.form.get("height"))
            profile.weight = safe_int(request.form.get("weight"))
            profile.calf_size = safe_int(request.form.get("calf_size"))
            profile.category = request.form.get("category", "")
            profile.source = request.form.get("source", "")
            profile.language = request.form.get("language", "")
            profile.city = request.form.get("city", "")
            profile.district = request.form.get("district", "")
            profile.village = request.form.get("village", "")
            profile.contact_name = request.form.get("contact_name", "")
            profile.contact_relation = request.form.get("contact_relation", "")
            profile.contact_phone = request.form.get("contact_phone", "")
            profile.caregiver_name = request.form.get("caregiver_name", "")
            profile.caregiver_relation = request.form.get("caregiver_relation", "")
            profile.caregiver_phone = request.form.get("caregiver_phone", "")
            profile.living_status = request.form.get("living_status", "")
            profile.education = request.form.get("education", "")
            profile.disease_history = request.form.get("disease_history", "")
            profile.care_summary = request.form.get("care_summary", "")
            profile.latitude = latitude
            profile.longitude = longitude
            db.session.add(profile)
            save_setting("client-payment-basis", str(client.id), request.form.get("payment_basis", "一般價"))
            extra = {key: request.form.get(key, "").strip() for key, _label in CLIENT_EXTRA_FIELDS if request.form.get(key, "").strip()}
            save_setting("client-extra", str(client.id), json.dumps(extra, ensure_ascii=False))
            if not item_id:
                db.session.add(ClientStatusHistory(
                    client_id=client.id, status="服務中", start_date=client.service_start,
                    reason="新增個案", notes="建立個案時自動產生。",
                ))
            record_detail_edit(client, profile, before)
            db.session.commit()
            flash("個案資料已儲存。", "success")
            return redirect(url_for("clients"))
        return render_template(
            "client_form.html", client=client, profile=profile,
            supervisors=active_supervisor_names(), form_errors=[], payment_basis=payment_basis, extra=extra, extra_fields=CLIENT_EXTRA_FIELDS,
        )

    @app.route("/legacy-clients/<int:item_id>", methods=["GET", "POST"])
    @login_required
    def client_detail_legacy(item_id: int):
        client = db.session.get(Client, item_id) or abort(404)
        if request.method == "POST":
            action = request.form.get("action", "").strip()
            if action == "care_plan":
                row = CarePlan(client_id=client.id, effective_from=parse_date(request.form.get("effective_from"), date.today()), effective_to=parse_date(request.form.get("effective_to")), cms_level=request.form.get("cms_level", client.cms_level), approved_amount=int(request.form.get("approved_amount") or 0), content=request.form.get("content", ""))
                db.session.add(row)
                log_action("照顧計畫", "新增", client.name)
            elif action == "status":
                client.status = request.form.get("status", client.status)
                client.notes = request.form.get("notes", client.notes)
                log_action("個案", "狀態異動", f"{client.name}:{client.status}")
            db.session.commit()
            flash("個案資料已更新。", "success")
            return redirect(url_for("client_detail", item_id=client.id))
        # The legacy URL is kept for old bookmarks, but it must use the same
        # complete detail context as the current client page.  Redirecting
        # avoids rendering a partial/stale template with missing parity data.
        return redirect(url_for("client_detail", item_id=client.id))

    @app.route("/clients/<int:item_id>", methods=["GET", "POST"])
    @login_required
    def client_detail(item_id: int):
        client = db.session.get(Client, item_id) or abort(404)
        try:
            client_extra = json.loads(setting_value("client-extra", str(client.id), "{}"))
        except (TypeError, json.JSONDecodeError):
            client_extra = {}
        if request.method == "POST":
            action = request.form.get("action", "").strip()
            if action in ("quota_save","quota_delete"):
                update_annual_limits(client,request.form)
                db.session.commit()
                return redirect(url_for("client_detail",item_id=item_id,tab="plan",plan_view="annual"))
            if action == "care_plan":
                effective_from = parse_date(request.form.get("effective_from"), date.today())
                effective_to = parse_date(request.form.get("effective_to"))
                require_date_order(effective_from, effective_to, "照顧計畫")
                lines = []
                for key,value in request.form.items():
                    if key.startswith("limit_") and value.strip():
                        item = db.get_or_404(ServiceItem,safe_int(key[6:]))
                        if not re.fullmatch(r"\d{1,6}(\.\d{1,2})?",value):
                            raise ValueError("核定數量請填非負數。")
                        lines.append(f"- {item.code} {item.name}：{value}次")
                plan_id = request.form.get("plan_id")
                plan = CarePlan.query.filter_by(client_id=item_id,id=safe_int(plan_id)).first_or_404() if plan_id else CarePlan(client_id=item_id)
                plan.effective_from, plan.effective_to = effective_from,effective_to
                plan.cms_level = request.form.get("cms_level",client.cms_level)
                plan.approved_amount = max(0,safe_int(request.form.get("approved_amount")))
                plan.content = request.form.get("content","") + ("\n核定服務項目：\n"+"\n".join(lines) if lines else "")
                db.session.add(plan)
                log_action("照顧計畫","修改" if plan_id else "新增",client.name)
            elif action == "plan_delete":
                if current_user.role!="管理員":
                    abort(403)
                plan = CarePlan.query.filter_by(client_id=item_id,id=safe_int(request.form.get("plan_id"))).first_or_404()
                db.session.delete(plan)
                log_action("照顧計畫","刪除",client.name)
            elif action in ("history_edit","history_delete"):
                row = ClientStatusHistory.query.filter_by(client_id=item_id,id=safe_int(request.form.get("history_id"))).first_or_404()
                if action=="history_delete":
                    if current_user.role!="管理員":
                        abort(403)
                    latest = ClientStatusHistory.query.filter_by(client_id=item_id).order_by(ClientStatusHistory.start_date.desc(),ClientStatusHistory.id.desc()).first()
                    if row.id==latest.id:
                        raise ValueError("目前狀態不可直接刪除，請使用狀態變更。")
                    db.session.delete(row)
                else:
                    row.reason=request.form.get("reason","").strip()
                    row.notes=request.form.get("notes","").strip()
                    if row.status!="服務中" and not row.reason:
                        raise ValueError("請填寫原因。")
                log_action("個案","修改歷程" if action=="history_edit" else "刪除歷程",client.name)
            elif action == "status":
                status_start = parse_date(request.form.get("start_date"), date.today())
                status_end = parse_date(request.form.get("end_date"))
                apply_client_status(
                    client, request.form.get("status", client.status), status_start, status_end,
                    request.form.get("reason", ""), request.form.get("notes", ""),
                )
                log_action("個案", "狀態變更", f"{client.name}:{client.status}")
            db.session.commit()
            flash("個案資料已儲存。", "success")
            return redirect(url_for("client_detail", item_id=client.id,tab="plan" if action in ("care_plan","plan_delete") else "status",plan_view="history" if action=="plan_delete" else None))

        view_month = request.args.get("month") or date.today().strftime("%Y-%m")
        try:
            month_start = datetime.strptime(view_month + "-01", "%Y-%m-%d").date()
        except ValueError:
            month_start = date.today().replace(day=1)
            view_month = month_start.strftime("%Y-%m")
        month_end = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1)
        schedule_query = Schedule.query.filter(Schedule.client_id == client.id, Schedule.service_date >= month_start, Schedule.service_date < month_end)
        service_code = request.args.get("service_code", "").strip()
        employee_filter = safe_int(request.args.get("employee_id"))
        status_filter = request.args.get("schedule_status", "").strip()
        funding_type = request.args.get("funding_type", "").strip()
        if service_code:
            child_ids = db.session.query(ScheduleServiceItem.schedule_id).join(ServiceItem).filter(ServiceItem.code == service_code)
            schedule_query = schedule_query.join(ServiceItem, Schedule.service_item_id == ServiceItem.id).filter(db.or_(ServiceItem.code == service_code, Schedule.id.in_(child_ids)))
        if employee_filter:
            schedule_query = schedule_query.filter(Schedule.employee_id == employee_filter)
        if status_filter:
            schedule_query = schedule_query.filter(Schedule.status == status_filter)
        if funding_type:
            child_ids = db.session.query(ScheduleServiceItem.schedule_id).filter(ScheduleServiceItem.item_type == funding_type)
            if not service_code:
                schedule_query = schedule_query.join(ServiceItem, Schedule.service_item_id == ServiceItem.id)
            schedule_query = schedule_query.filter(db.or_(ServiceItem.item_type == funding_type, Schedule.id.in_(child_ids)))
        schedules = schedule_query.order_by(Schedule.service_date, Schedule.start_time).all()
        records = ServiceRecord.query.filter(ServiceRecord.client_id == client.id, ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end).order_by(ServiceRecord.service_date.desc()).all()
        schedule_by_date: dict[date, list[Schedule]] = {}
        for schedule in schedules:
            schedule_by_date.setdefault(schedule.service_date, []).append(schedule)
        plans = CarePlan.query.filter_by(client_id=client.id).order_by(CarePlan.effective_from.desc()).all()
        latest_plan = plans[0] if plans else None
        used_amount = sum(row.quantity * row.service_item.price for row in records)
        planned_amount = sum(
            sum(item.quantity * item.service_item.price for item in row.service_items)
            if row.service_items else row.quantity * row.service_item.price
            for row in schedules
        )
        active_tab = request.args.get("tab", "basic")
        if active_tab == "care-plan":
            # Reminder links historically used this alias; keep them opening
            # the same care-plan panel as the current navigation.
            active_tab = "plan"
        if active_tab not in {"basic", "plan", "records", "schedule", "service-times", "status", "health", "audit"}:
            active_tab = "basic"
        quota_rows = []
        if active_tab == "schedule":
            plan = next((p for p in plans if p.effective_from < month_end and (not p.effective_to or p.effective_to >= month_start)), None)
            limits = {}
            for code, qty in re.findall(r"(?m)^- (\S+) [^\n]*?：([0-9]+(?:\.[0-9]+)?)", plan.content or "" if plan else ""):
                limits[code] = limits.get(code, 0) + float(qty)
            grouped = {}
            def group(item, funding):
                return grouped.setdefault((item.id, funding), [funding, item.code, item.name,
                    limits.get(item.code, "—") if funding != "自費" else "—", 0, 0, 0])
            details = [["日期","起始時間","結束時間","居服員","補助類型","編號","服務項目","數量","狀態","備註"]]
            for shift in schedules:
                for part in shift.service_items or [shift]:
                    item = part.service_item
                    funding = getattr(part, "item_type", "") or item.item_type
                    if (service_code and item.code != service_code) or (funding_type and funding_type != funding):
                        continue
                    group(item, funding)[4] += part.quantity
                    details.append([shift.service_date.isoformat(),(part.start_time or shift.start_time).strftime("%H:%M"),
                        (part.end_time or shift.end_time).strftime("%H:%M"),shift.employee.name,funding,item.code,
                        item.name,part.quantity,shift.status,shift.notes])
            for rec in records:
                item = rec.service_item
                if employee_filter and rec.employee_id != employee_filter or service_code and item.code != service_code:
                    continue
                if status_filter and (not rec.schedule or rec.schedule.status != status_filter):
                    continue
                part = next((p for p in rec.schedule.service_items if p.service_item_id == item.id), None) if rec.schedule else None
                funding = getattr(part, "item_type", "") or item.item_type
                if funding_type and funding != funding_type:
                    continue
                row = group(item, funding)
                row[5] += rec.quantity
                row[6] += rec.quantity * item.price
            quota_rows = sorted(grouped.values(),key=lambda r:(r[0] or "",r[1]))
            planned_amount = sum(r[4] * db.session.get(ServiceItem,k[0]).price for k,r in grouped.items())
            used_amount = sum(r[6] for r in quota_rows)
            latest_plan = plan
            if request.args.get("download") == "xlsx":
                header = ["補助類型","編號","服務項目","核定服務數量","預排班數量","已服務數量","使用額度小計"]
                data = xlsx_bytes_from_tables([("個案班表",details),("額度摘要",[header,*quota_rows])])
                return send_file(io.BytesIO(data),as_attachment=True,download_name=f"{view_month}_個案班表.xlsx")
        plan_view = request.args.get("plan_view", "current")
        if plan_view not in {"current", "history", "annual"}:
            plan_view = "current"
        return render_template(
            "client_detail.html", client=client,
            annual=list(annual_rows(client.id)) if active_tab=="plan" and plan_view=="annual" else [],
            annual_prices={i.code:i.price for i in ServiceItem.query.filter(ServiceItem.code.in_(["GA09","SC09"]))},
            quota_rows=quota_rows, quota_items=ServiceItem.query.filter_by(active=True).order_by(ServiceItem.code).all() if active_tab=="plan" else [], payment_basis=setting_value("client-payment-basis",str(client.id),"一般價"), plans=plans, latest_plan=latest_plan,
            schedules=schedules, schedule_by_date=schedule_by_date,
            calendar_weeks=Calendar(firstweekday=6).monthdatescalendar(month_start.year, month_start.month),
            view_month=view_month, month_start=month_start,
            active_tab=active_tab,
            plan_view=plan_view,
            records=records, used_amount=used_amount, planned_amount=planned_amount,
            forms=FormRecord.query.filter_by(client_id=client.id).order_by(FormRecord.filled_on.desc()).limit(30).all(),
            health=HealthRecord.query.filter_by(client_id=client.id).filter(~HealthRecord.record_type.in_(["footprint","covid","flu","pcv"])).order_by(HealthRecord.recorded_on.desc()).limit(30).all(),
            status_history=ClientStatusHistory.query.filter_by(client_id=client.id).order_by(ClientStatusHistory.start_date.desc(),ClientStatusHistory.id.desc()).all(),
            schedule_employees=Employee.query.filter_by(status="在職").order_by(Employee.name).all(),
            schedule_items=ServiceItem.query.filter_by(active=True).order_by(ServiceItem.code).all(),
            lcms_documents=EntityDocument.query.filter_by(entity_type="client", entity_id=client.id, kind="lcms-care-plan").order_by(EntityDocument.recorded_on.desc()).all(),
            client_options=Client.query.order_by(Client.name).all(),
            client_audit=detail_history(client) if active_tab=="audit" else [],
            client_extra=client_extra, extra_fields=CLIENT_EXTRA_FIELDS,
            today=date.today(),
        )

    @app.route("/clients/<int:item_id>/service-times", methods=["GET", "POST"])
    @login_required
    def client_service_times(item_id: int):
        client = db.session.get(Client, item_id) or abort(404)
        if request.method == "POST":
            service_item_id = safe_int(request.form.get("service_item_id"))
            service_item = db.session.get(ServiceItem, service_item_id) or abort(404)
            row = PersonalizedServiceTime.query.filter_by(client_id=item_id, service_item_id=service_item_id).first()
            if not row:
                row = PersonalizedServiceTime(client_id=item_id, service_item_id=service_item_id)
            row.minutes = max(1, safe_int(request.form.get("minutes"), service_item.unit_minutes))
            row.bind_service_time = request.form.get("bind_service_time") == "on"
            row.notes = request.form.get("notes", "")
            db.session.add(row)
            log_action("個人化服務時間", "儲存", f"{client.name}:{service_item.code}")
            db.session.commit()
            flash("個人化服務時間已儲存。", "success")
            return redirect(url_for("client_service_times", item_id=item_id))
        custom = {row.service_item_id: row for row in PersonalizedServiceTime.query.filter_by(client_id=item_id).all()}
        return render_template("client_service_times.html", client=client, items=ServiceItem.query.filter_by(active=True).order_by(ServiceItem.code).all(), custom=custom, client_options=Client.query.order_by(Client.name).all())

    @app.get("/clients/<int:item_id>/service-time-defaults")
    @login_required
    def client_service_time_defaults(item_id: int):
        db.session.get(Client, item_id) or abort(404)
        items = ServiceItem.query.filter_by(active=True).all()
        return jsonify({"minutes": {str(item.id): effective_service_minutes(item_id, item) for item in items}})

    @app.post("/clients/<int:item_id>/service-times/<int:service_item_id>/reset")
    @login_required
    def client_service_time_reset(item_id: int, service_item_id: int):
        client = db.get_or_404(Client, item_id)
        db.get_or_404(ServiceItem, service_item_id)
        row = PersonalizedServiceTime.query.filter_by(client_id=item_id, service_item_id=service_item_id).first()
        if row:
            db.session.delete(row)
            log_action("個人化服務時間", "恢復預設", f"{client.name}:{service_item_id}")
            db.session.commit()
            flash("已恢復使用機構預設服務時間。", "success")
        else:
            flash("此項目原本就是機構預設時間。", "success")
        return redirect(url_for("client_service_times", item_id=item_id))

    @app.route("/clients/<int:item_id>/documents/<kind>", methods=["GET", "POST"])
    @login_required
    def client_documents(item_id: int, kind: str):
        client = db.session.get(Client, item_id) or abort(404)
        if kind not in CLIENT_DOCUMENT_KINDS:
            abort(404)
        form_fields = CLIENT_DOCUMENT_FIELDS.get(kind, [])
        if request.method == "POST":
            uploads = request.files.getlist("attachment")
            upload = next((item for item in uploads if item and item.filename), None)
            attachment_data = upload.read() if upload and upload.filename else None
            drawing_data = request.form.get("drawing_data", "").strip()
            drawing_name = ""
            drawing_type = ""
            if drawing_data:
                match = re.fullmatch(r"data:(image/(?:png|jpeg));base64,([A-Za-z0-9+/=]+)", drawing_data)
                if not match:
                    flash("繪圖資料格式不正確，請重新繪製。", "error")
                    return redirect(url_for("client_documents", item_id=item_id, kind=kind))
                try:
                    decoded = base64.b64decode(match.group(2), validate=True)
                except (ValueError, base64.binascii.Error):
                    flash("繪圖資料格式不正確，請重新繪製。", "error")
                    return redirect(url_for("client_documents", item_id=item_id, kind=kind))
                if len(decoded) > 10 * 1024 * 1024:
                    flash("繪圖檔案不可超過 10 MB。", "error")
                    return redirect(url_for("client_documents", item_id=item_id, kind=kind))
                attachment_data = decoded
                drawing_type = match.group(1)
                drawing_name = "家系圖-繪製.png" if drawing_type == "image/png" else "家系圖-繪製.jpg"
            if attachment_data and len(attachment_data) > 10 * 1024 * 1024:
                flash("附件不可超過 10 MB。", "error")
                return redirect(url_for("client_documents", item_id=item_id, kind=kind))
            field_values = tocc_values(form_fields) if kind=="tocc-record" else {field[0]: request.form.get(field[0], "").strip() for field in form_fields}
            notes = request.form.get("content", "").strip()
            content = json.dumps({"fields": field_values, "notes": notes}, ensure_ascii=False) if form_fields else notes
            document_id = safe_int(request.form.get("document_id"))
            row = EntityDocument.query.filter_by(id=document_id, entity_type="client", entity_id=item_id, kind=kind).first() if document_id else None
            verb = "更新" if row else "新增"
            row = row or EntityDocument(
                entity_type="client", entity_id=item_id, kind=kind,
                title=request.form.get("title", "").strip() or CLIENT_DOCUMENT_KINDS[kind],
                recorded_on=parse_date(request.form.get("recorded_on"), date.today()),
                status=request.form.get("status", "完成"),
                content=content,
                attachment_name=drawing_name or (upload.filename if upload and upload.filename else ""),
                attachment_type=drawing_type or (upload.mimetype if upload and upload.filename else ""),
                attachment_data=attachment_data,
                created_by=current_user.name,
            )
            row.title = request.form.get("title", "").strip() or CLIENT_DOCUMENT_KINDS[kind]
            row.recorded_on = parse_date(request.form.get("recorded_on"), date.today())
            row.status = request.form.get("status", "完成")
            row.content = content
            if attachment_data is not None:
                row.attachment_name = drawing_name or (upload.filename if upload and upload.filename else "")
                row.attachment_type = drawing_type or (upload.mimetype if upload and upload.filename else "")
                row.attachment_data = attachment_data
            db.session.add(row)
            log_action(CLIENT_DOCUMENT_KINDS[kind], verb, client.name)
            db.session.commit()
            flash("紀錄已儲存。", "success")
            return redirect(url_for("client_documents", item_id=item_id, kind=kind))
        rows = EntityDocument.query.filter_by(entity_type="client", entity_id=item_id, kind=kind).order_by(EntityDocument.recorded_on.desc(), EntityDocument.id.desc()).all()
        document_data = {row.id: _document_payload(row.content) for row in rows}
        edit_row = EntityDocument.query.filter_by(id=safe_int(request.args.get("edit")), entity_type="client", entity_id=item_id, kind=kind).first() if request.args.get("edit") else None
        if kind == "tocc-record":
            return tocc_view(client, "client", rows, edit_row, form_fields)
        if request.args.get("export")=="report" and kind in ("care-evaluation","regular-evaluation","worker-record"):
            return detail_export(kind,CLIENT_DOCUMENT_KINDS[kind],rows,form_fields)
        return render_template("entity_documents.html", entity=client, entity_type="client", kind=kind, kind_label=CLIENT_DOCUMENT_KINDS[kind], rows=rows, document_data=document_data, form_fields=form_fields, edit_row=edit_row, edit_payload=_document_payload(edit_row.content) if edit_row else {}, back_url=url_for("client_detail", item_id=item_id), today=date.today().isoformat(), client_options=Client.query.order_by(Client.name).all())

    @app.post("/clients/<int:item_id>/status")
    @login_required
    def client_status(item_id: int):
        client = db.get_or_404(Client, item_id)
        next_status = request.form.get("status", "").strip()
        if client.status == "結案" and next_status == "服務中" and current_user.role != "管理員":
            raise ValueError("重新啟用已結案個案限管理員操作。")
        status_start = parse_date(request.form.get("start_date"), date.today())
        status_end = parse_date(request.form.get("end_date"))
        changed = apply_client_status(
            client, next_status, status_start, status_end,
            request.form.get("reason", ""), request.form.get("notes", ""),
        )
        log_action("個案", "狀態變更", f"{client.name}:{next_status}")
        db.session.commit()
        flash(f"個案已設為「{next_status}」。" if changed else f"個案原本已是「{next_status}」，未重複建立紀錄。", "success")
        return redirect(request.form.get("return_to") or url_for("client_detail", item_id=client.id, tab="status"))

    @app.post("/clients/<int:item_id>/close")
    @login_required
    @admin_required
    def client_close(item_id: int):
        client = db.get_or_404(Client, item_id)
        apply_client_status(client, "結案", date.today(), reason="管理員結案", notes="保留歷史服務與表單關聯資料。")
        log_action("個案", "結案", client.name)
        db.session.commit()
        flash("個案已結案，歷史服務與表單資料已保留。", "success")
        return redirect(url_for("clients"))

    @app.post("/clients/<int:item_id>/delete")
    @login_required
    @admin_required
    def client_delete(item_id: int):
        client = db.get_or_404(Client, item_id)
        schedule_ids = [row.id for row in Schedule.query.filter_by(client_id=item_id).all()]
        linked_counts = {
            "班表": len(schedule_ids),
            "服務紀錄": ServiceRecord.query.filter_by(client_id=item_id).count(),
            "照顧計畫": CarePlan.query.filter_by(client_id=item_id).count(),
            "專屬服務時間": PersonalizedServiceTime.query.filter_by(client_id=item_id).count(),
            "訪視紀錄": VisitRecord.query.filter_by(client_id=item_id).count(),
            "表單紀錄": FormRecord.query.filter_by(client_id=item_id).count(),
            "合約": Contract.query.filter_by(client_id=item_id).count(),
            "防疫紀錄": HealthRecord.query.filter_by(client_id=item_id).count(),
            "滿意度紀錄": SatisfactionFeedback.query.filter_by(client_id=item_id).count(),
        }
        summary = "、".join(f"{label}{count}筆" for label, count in linked_counts.items() if count) or "沒有關聯紀錄"
        EntityDocument.query.filter_by(entity_type="client", entity_id=item_id).delete(synchronize_session=False)
        ExternalRecord.query.filter_by(entity_type="client", entity_id=item_id).delete(synchronize_session=False)
        ServiceRecord.query.filter_by(client_id=item_id).delete(synchronize_session=False)
        if schedule_ids:
            # Bulk deletion bypasses ORM relationship cascades, so remove the
            # schedule-owned rows explicitly before deleting the schedules.
            series_ids = [row.series_id for row in ScheduleOccurrence.query.filter(ScheduleOccurrence.schedule_id.in_(schedule_ids)).all()]
            ScheduleOccurrence.query.filter(ScheduleOccurrence.schedule_id.in_(schedule_ids)).delete(synchronize_session=False)
            ScheduleServiceItem.query.filter(ScheduleServiceItem.schedule_id.in_(schedule_ids)).delete(synchronize_session=False)
            ScheduleStatusHistory.query.filter(ScheduleStatusHistory.schedule_id.in_(schedule_ids)).delete(synchronize_session=False)
            Schedule.query.filter(Schedule.id.in_(schedule_ids)).delete(synchronize_session=False)
            if series_ids:
                ScheduleSeries.query.filter(ScheduleSeries.id.in_(series_ids), ~ScheduleSeries.occurrences.any()).delete(synchronize_session=False)
        CarePlan.query.filter_by(client_id=item_id).delete(synchronize_session=False)
        PersonalizedServiceTime.query.filter_by(client_id=item_id).delete(synchronize_session=False)
        VisitRecord.query.filter_by(client_id=item_id).delete(synchronize_session=False)
        FormRecord.query.filter_by(client_id=item_id).delete(synchronize_session=False)
        Contract.query.filter_by(client_id=item_id).delete(synchronize_session=False)
        HealthRecord.query.filter_by(client_id=item_id).delete(synchronize_session=False)
        SatisfactionFeedback.query.filter_by(client_id=item_id).delete(synchronize_session=False)
        ClientStatusHistory.query.filter_by(client_id=item_id).delete(synchronize_session=False)
        name = client.name
        AppSetting.query.filter(AppSetting.section=="detail-audit",AppSetting.value.startswith(f'["client", {client.id}, ')).delete(synchronize_session=False)
        AppSetting.query.filter_by(section="client-annual-quota",key=str(client.id)).delete()
        db.session.delete(client)
        log_action("個案", "刪除個案", f"{name}（{summary}）")
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("刪除失敗，資料尚未變更；請查看系統日誌。", "error")
            return redirect(url_for("client_detail", item_id=item_id))
        flash(f"個案已刪除（{summary}）。", "success")
        return redirect(url_for("clients"))

    @app.post("/clients/<int:item_id>/force-delete")
    @login_required
    @admin_required
    def client_force_delete(item_id: int):
        """管理員專用：連同個案所有歷史資料永久清除。"""
        client = db.get_or_404(Client, item_id)
        if request.form.get("confirm_force") != "1" or request.form.get("case_no", "").strip() != client.case_no:
            flash("強制刪除未完成：請勾選確認並輸入完全相同的案號。", "error")
            return redirect(url_for("client_detail", item_id=item_id))

        schedule_ids = [row.id for row in Schedule.query.filter_by(client_id=item_id).all()]
        linked_counts = {
            "班表": len(schedule_ids),
            "服務紀錄": ServiceRecord.query.filter_by(client_id=item_id).count(),
            "照顧計畫": CarePlan.query.filter_by(client_id=item_id).count(),
            "專屬服務時間": PersonalizedServiceTime.query.filter_by(client_id=item_id).count(),
            "訪視紀錄": VisitRecord.query.filter_by(client_id=item_id).count(),
            "表單紀錄": FormRecord.query.filter_by(client_id=item_id).count(),
            "合約": Contract.query.filter_by(client_id=item_id).count(),
            "防疫紀錄": HealthRecord.query.filter_by(client_id=item_id).count(),
            "滿意度紀錄": SatisfactionFeedback.query.filter_by(client_id=item_id).count(),
        }
        name = client.name
        try:
            ServiceRecord.query.filter_by(client_id=item_id).delete(synchronize_session=False)
            if schedule_ids:
                series_ids = [row.series_id for row in ScheduleOccurrence.query.filter(ScheduleOccurrence.schedule_id.in_(schedule_ids)).all()]
                ScheduleOccurrence.query.filter(ScheduleOccurrence.schedule_id.in_(schedule_ids)).delete(synchronize_session=False)
                ScheduleServiceItem.query.filter(ScheduleServiceItem.schedule_id.in_(schedule_ids)).delete(synchronize_session=False)
                ScheduleStatusHistory.query.filter(ScheduleStatusHistory.schedule_id.in_(schedule_ids)).delete(synchronize_session=False)
                Schedule.query.filter(Schedule.id.in_(schedule_ids)).delete(synchronize_session=False)
                if series_ids:
                    ScheduleSeries.query.filter(ScheduleSeries.id.in_(series_ids), ~ScheduleSeries.occurrences.any()).delete(synchronize_session=False)
            CarePlan.query.filter_by(client_id=item_id).delete(synchronize_session=False)
            PersonalizedServiceTime.query.filter_by(client_id=item_id).delete(synchronize_session=False)
            VisitRecord.query.filter_by(client_id=item_id).delete(synchronize_session=False)
            FormRecord.query.filter_by(client_id=item_id).delete(synchronize_session=False)
            Contract.query.filter_by(client_id=item_id).delete(synchronize_session=False)
            HealthRecord.query.filter_by(client_id=item_id).delete(synchronize_session=False)
            SatisfactionFeedback.query.filter_by(client_id=item_id).delete(synchronize_session=False)
            ClientStatusHistory.query.filter_by(client_id=item_id).delete(synchronize_session=False)
            EntityDocument.query.filter_by(entity_type="client", entity_id=item_id).delete(synchronize_session=False)
            ExternalRecord.query.filter_by(entity_type="client", entity_id=item_id).delete(synchronize_session=False)
            AppSetting.query.filter(AppSetting.section=="detail-audit",AppSetting.value.startswith(f'["client", {client.id}, ')).delete(synchronize_session=False)
            AppSetting.query.filter_by(section="client-annual-quota",key=str(client.id)).delete()
            db.session.delete(client)
            log_action("個案", "強制永久刪除", f"{name}（案號 {client.case_no}；" + "、".join(f"{k}{v}筆" for k, v in linked_counts.items() if v) + "）")
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("強制刪除失敗，資料尚未變更；請先備份資料庫並查看系統日誌。", "error")
            return redirect(url_for("client_detail", item_id=item_id))
        deleted_summary = "、".join(f"{k}{v}筆" for k, v in linked_counts.items() if v) or "沒有關聯紀錄"
        flash(f"已永久清除個案「{name}」及其資料（{deleted_summary}）。此操作無法復原。", "success")
        return redirect(url_for("clients"))

    @app.route("/employees")
    @login_required
    def employees():
        employee_tab = "credits" if request.args.get("tab") == "credits" else "list"
        q = request.args.get("q", "").strip()
        code = request.args.get("code", "").strip()
        name = request.args.get("name", "").strip()
        id_no = request.args.get("id_no", "").strip()
        gender = request.args.get("gender", "")
        birth_date = request.args.get("birth_date", "").strip().replace("/", "-")
        age = request.args.get("age", "").strip()
        phone = request.args.get("phone", "").strip()
        supervisor = request.args.get("supervisor", "").strip()
        deputy = request.args.get("deputy", "").strip()
        district = request.args.get("district", "").strip()
        status = request.args.get("status", "在職")
        role = request.args.get("role", "")
        category = request.args.get("category", "")
        hire_date = request.args.get("hire_date", "").strip().replace("/", "-")
        leave_date = request.args.get("leave_date", "").strip().replace("/", "-")
        mine = request.args.get("mine") == "1"
        query = Employee.query.outerjoin(EmployeeProfile)
        if q:
            query = query.filter(db.or_(Employee.name.contains(q), Employee.code.contains(q), Employee.role.contains(q), Employee.phone.contains(q), EmployeeProfile.id_no.contains(q), EmployeeProfile.district.contains(q)))
        if code:
            query = query.filter(Employee.code.contains(code))
        if name:
            query = query.filter(Employee.name.contains(name))
        if id_no:
            query = query.filter(EmployeeProfile.id_no.contains(id_no))
        if gender:
            query = query.filter(Employee.gender.in_({"男性": ["男性", "男", "1"], "女性": ["女性", "女", "0"]}.get(gender, [gender])))
        if birth_date:
            query = query.filter(db.cast(EmployeeProfile.birth_date, db.String).contains(birth_date))
        if phone:
            query = query.filter(Employee.phone.contains(phone))
        if supervisor:
            query = query.filter(Employee.supervisor.contains(supervisor))
        if deputy:
            query = query.filter(EmployeeProfile.deputy_supervisor.contains(deputy))
        if district:
            query = query.filter(EmployeeProfile.district.contains(district))
        if status:
            query = query.filter(Employee.status == status)
        if role:
            query = query.filter(Employee.role.contains(role))
        if category:
            query = query.filter(Employee.category == category)
        if mine:
            query = query.filter(db.or_(Employee.supervisor == current_user.name, Employee.name == current_user.name))
        if hire_date:
            query = query.filter(db.cast(Employee.hire_date, db.String).contains(hire_date))
        if leave_date:
            query = query.filter(db.cast(EmployeeProfile.leave_date, db.String).contains(leave_date))
        if employee_tab == "credits" and request.args.get("operator", "").strip():
            # Remote credit lookups are suspended; local certificates have no lookup operator.
            query = query.filter(db.false())
        sort_columns = {
            "code": Employee.code, "name": Employee.name, "id_no": EmployeeProfile.id_no,
            "gender": Employee.gender, "birth_date": EmployeeProfile.birth_date,
            "age": EmployeeProfile.birth_date, "role": Employee.role,
            "supervisor": Employee.supervisor, "deputy": EmployeeProfile.deputy_supervisor,
            "phone": Employee.phone, "district": EmployeeProfile.district,
            "category": Employee.category, "status": Employee.status,
            "hire_date": Employee.hire_date, "leave_date": EmployeeProfile.leave_date,
        }
        key = request.args.get("sort", "code")
        column = sort_columns.get(key, Employee.code)
        descending = request.args.get("dir", "desc") == "desc"
        order = column.desc() if descending != (key == "age") else column.asc()
        employee_rows = query.order_by(order, Employee.id).all()
        if age:
            employee_rows = [
                employee for employee in employee_rows
                if employee.profile and employee.profile.birth_date and age in str(
                    date.today().year - employee.profile.birth_date.year -
                    ((date.today().month, date.today().day) < (employee.profile.birth_date.month, employee.profile.birth_date.day))
                )
            ]
        size = safe_int(request.args.get("size"), 10)
        if size not in (10, 20, 50, 100):
            size = 10
        pages = max(1, (len(employee_rows) + size - 1) // size)
        page = min(pages, max(1, safe_int(request.args.get("page"), 1)))
        if employee_tab == "credits":
            employee_rows = employee_rows[(page - 1) * size:page * size]
        categories = [v for v, in db.session.query(Employee.category).distinct().order_by(Employee.category) if v]
        return render_template(
            "employees.html", employees=employee_rows, q=q, page=page, pages=pages, size=size,
            categories=categories, sort_key=key, descending=descending,
            filters=request.args, today=date.today(), supervisors=active_supervisor_names(),
            employee_tab=employee_tab,
            status_counts={
                "全部": Employee.query.count(),
                "在職": Employee.query.filter_by(status="在職").count(),
                "離職": Employee.query.filter_by(status="離職").count(),
            },
        )

    @app.post("/employees/bulk-supervisor")
    @login_required
    def employees_bulk_supervisor():
        ids = [safe_int(value) for value in request.form.getlist("selected") if safe_int(value)]
        supervisor = request.form.get("supervisor", "").strip()
        if not ids:
            flash("請先勾選至少一位員工。", "error")
        elif supervisor not in active_supervisor_names():
            flash("請從在職督導員清單中選擇主責督導。", "error")
        else:
            updated = Employee.query.filter(Employee.id.in_(ids)).update({Employee.supervisor: supervisor}, synchronize_session=False)
            log_action("員工", "批次主責設定", f"{updated}筆 → {supervisor}")
            db.session.commit()
            flash(f"已更新 {updated} 位員工的主責督導。", "success")
        return redirect(url_for("employees"))

    @app.route("/employees/new", methods=["GET", "POST"])
    @app.route("/employees/<int:item_id>/edit", methods=["GET", "POST"])
    @login_required
    def employee_form(item_id: Optional[int] = None):
        employee = db.get_or_404(Employee, item_id) if item_id else Employee(hire_date=date.today(), status="在職")
        profile = employee.profile if item_id and employee.profile else EmployeeProfile()
        if request.method == "POST":
            before = detail_snapshot(employee, profile) if item_id else {}
            code = request.form.get("code", "").strip()
            name = request.form.get("name", "").strip()
            id_no = re.sub(r"\s+", "", request.form.get("id_no", "")).upper()
            errors: list[str] = []
            if not code:
                errors.append("請填寫員工編號。")
            if not name:
                errors.append("請填寫姓名。")
            duplicate = Employee.query.filter(Employee.code == code)
            if item_id:
                duplicate = duplicate.filter(Employee.id != item_id)
            if duplicate.first():
                errors.append(f"員工編號「{code}」已存在，請使用不同編號。")
            if id_no:
                duplicate_id = Employee.query.join(EmployeeProfile).filter(db.func.upper(EmployeeProfile.id_no) == id_no)
                if item_id:
                    duplicate_id = duplicate_id.filter(Employee.id != item_id)
                if duplicate_id.first():
                    errors.append(f"身分證字號「{id_no}」已有員工使用，請先確認是否重複建檔。")
            hire_date = parse_date(request.form.get("hire_date"), date.today())
            weekly_hours = safe_int(request.form.get("weekly_hours"), 40)
            latitude = safe_float(request.form.get("latitude"))
            longitude = safe_float(request.form.get("longitude"))
            if weekly_hours <= 0 or weekly_hours > 168:
                errors.append("每週工時必須介於 1 到 168 小時。")
            try:
                require_coordinates(latitude, longitude)
            except ValueError as error:
                errors.append(str(error))
            if errors:
                return render_template(
                    "employee_form.html", employee=employee, profile=profile,
                    supervisors=active_supervisor_names(), form_errors=errors,
                    extra=_employee_extra(employee.id) if employee.id else {}, extra_fields=EMPLOYEE_EXTRA_FIELDS,
                ), 400
            employee.code = code
            employee.name = name
            employee.gender = request.form.get("gender", "")
            employee.phone = request.form.get("phone", "")
            selected_roles = [role.strip() for role in request.form.getlist("role") if role.strip()]
            employee.role = " ".join(selected_roles) or "居服員"
            employee.category = request.form.get("category", "居服")
            employee.supervisor = request.form.get("supervisor", "")
            employee.hire_date = hire_date
            employee.salary_type = request.form.get("salary_type", "時薪制")
            employee.hourly_rate = max(0, safe_int(request.form.get("hourly_rate")))
            employee.monthly_salary = max(0, safe_int(request.form.get("monthly_salary")))
            if not item_id:
                employee.status = "在職"
            employee.address = request.form.get("address", "")
            employee.notes = request.form.get("notes", "")
            db.session.add(employee)
            db.session.flush()
            profile.employee_id = employee.id
            profile.id_no = id_no
            profile.birth_date = parse_date(request.form.get("birth_date"))
            profile.nationality = request.form.get("nationality", "本國")
            profile.email = request.form.get("email", "")
            profile.home_phone = request.form.get("home_phone", "")
            profile.line_id = request.form.get("line_id", "")
            profile.city = request.form.get("city", "")
            profile.district = request.form.get("district", "")
            profile.deputy_supervisor = request.form.get("deputy_supervisor", "")
            profile.job_type = request.form.get("job_type", "全職")
            profile.weekly_hours = weekly_hours
            profile.skills = request.form.get("skills", "")
            profile.service_areas = request.form.get("service_areas", "")
            profile.emergency_name = request.form.get("emergency_name", "")
            profile.emergency_phone = request.form.get("emergency_phone", "")
            profile.emergency_relation = request.form.get("emergency_relation", "")
            profile.latitude = latitude
            profile.longitude = longitude
            db.session.add(profile)
            employee_extra = {key: request.form.get(key, "").strip() for key, _label in EMPLOYEE_EXTRA_FIELDS if request.form.get(key, "").strip()}
            save_setting("employee-extra", str(employee.id), json.dumps(employee_extra, ensure_ascii=False))
            record_detail_edit(employee, profile, before)
            db.session.commit()
            flash("員工資料已儲存。", "success")
            return redirect(url_for("employees"))
        return render_template(
            "employee_form.html", employee=employee, profile=profile,
            supervisors=active_supervisor_names(), form_errors=[],
            extra=_employee_extra(employee.id) if employee.id else {}, extra_fields=EMPLOYEE_EXTRA_FIELDS,
        )

    @app.route("/employees/<int:item_id>", methods=["GET", "POST"])
    @login_required
    def employee_detail(item_id: int):
        employee = db.session.get(Employee, item_id) or abort(404)
        if request.method == "POST":
            action = request.form.get("action", "").strip()
            if action == "leave":
                start_date = parse_date(request.form.get("start_date"), date.today())
                end_date = parse_date(request.form.get("end_date"), date.today())
                require_date_order(start_date, end_date, "請假")
                db.session.add(LeaveRecord(employee_id=employee.id, leave_type=request.form.get("leave_type", "事假"), start_date=start_date, end_date=end_date, status={"同意休假": "已核准"}.get(request.form.get("status", "已核准"), request.form.get("status", "已核准")), notes=request.form.get("notes", "")))
                log_action("請假", "新增", employee.name)
            elif action == "certificate":
                issued_on = parse_date(request.form.get("issued_on"))
                expires_on = parse_date(request.form.get("expires_on"))
                require_date_order(issued_on, expires_on, "證書")
                certificate_id = safe_int(request.form.get("certificate_id"))
                certificate = Certificate.query.filter_by(id=certificate_id, employee_id=employee.id).first() if certificate_id else None
                if certificate is None:
                    certificate = Certificate(employee_id=employee.id)
                    db.session.add(certificate)
                    verb = "新增"
                else:
                    verb = "更新"
                certificate.cert_type = request.form["cert_type"]
                certificate.cert_no = request.form.get("cert_no", "")
                certificate.issued_on = issued_on
                certificate.expires_on = expires_on
                certificate.notes = request.form.get("notes", "")
                db.session.flush()
                course = {}
                for key in ("course_year", "course_minutes", "course_points"):
                    value = request.form.get(key, "").strip()
                    if value:
                        if not re.fullmatch(r"\d{1,6}(?:\.\d{1,2})?" if key=="course_points" else r"\d{1,6}", value):
                            raise ValueError("進修年度、時數及積分請填正確的非負數值。")
                        if key=="course_year" and not 1900 <= int(value) <= 2100:
                            raise ValueError("請以西元年填寫進修年度。")
                        course[key] = value
                save_setting("certificate-course", str(certificate.id), json.dumps(course))
                log_action("證書", verb, employee.name)
            elif action == "certificate_delete":
                certificate = Certificate.query.filter_by(id=safe_int(request.form.get("certificate_id")), employee_id=employee.id).first()
                if certificate:
                    AppSetting.query.filter_by(section="certificate-course",key=str(certificate.id)).delete()
                    db.session.delete(certificate)
                    log_action("證書", "刪除", employee.name)
            elif action == "feedback":
                client_id = safe_int(request.form.get("client_id")) or None
                if client_id:
                    db.get_or_404(Client, client_id)
                feedback_id = safe_int(request.form.get("feedback_id"))
                feedback = SatisfactionFeedback.query.filter_by(id=feedback_id, employee_id=employee.id).first() if feedback_id else None
                if feedback is None:
                    feedback = SatisfactionFeedback(employee_id=employee.id)
                    db.session.add(feedback)
                    verb = "新增"
                else:
                    verb = "更新"
                feedback.client_id = client_id
                feedback.recorded_on = parse_date(request.form.get("recorded_on"), date.today())
                feedback.score = max(1, min(5, safe_int(request.form.get("score"), 5)))
                feedback.category = request.form.get("category", "服務品質")
                feedback.content = request.form.get("content", "")
                log_action("滿意度回饋", verb, employee.name)
            elif action == "feedback_delete":
                feedback = SatisfactionFeedback.query.filter_by(id=safe_int(request.form.get("feedback_id")), employee_id=employee.id).first()
                if feedback:
                    db.session.delete(feedback)
                    log_action("滿意度回饋", "刪除", employee.name)
            db.session.commit()
            if action in {"certificate_delete", "feedback_delete"}:
                message = "員工紀錄已刪除。"
            elif action in {"certificate", "feedback"} and (request.form.get("certificate_id") or request.form.get("feedback_id")):
                message = "員工紀錄已更新。"
            else:
                message = "員工紀錄已新增。"
            flash(message, "success")
            return redirect(url_for("employee_detail", item_id=employee.id, tab="certificate" if action.startswith("certificate") else "feedback" if action.startswith("feedback") else "basic"))
        view_month = request.args.get("month") or date.today().strftime("%Y-%m")
        try:
            month_start = datetime.strptime(view_month + "-01", "%Y-%m-%d").date()
        except ValueError:
            month_start = date.today().replace(day=1)
            view_month = month_start.strftime("%Y-%m")
        month_end = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1)
        if request.args.get("tab")=="schedule" and request.args.get("download")=="xlsx":
            data = employee_schedule_xlsx_bytes(ReportJob(year_month=view_month),{"employee_id":employee.id},month_start,month_end)
            return send_file(io.BytesIO(data),as_attachment=True,download_name=f"{view_month}_居服班表.xlsx")
        schedules = Schedule.query.filter(Schedule.employee_id == employee.id, Schedule.service_date >= month_start, Schedule.service_date < month_end).order_by(Schedule.service_date, Schedule.start_time).all()
        schedule_by_date: dict[date, list[Schedule]] = {}
        for schedule in schedules:
            schedule_by_date.setdefault(schedule.service_date, []).append(schedule)
        scheduled_minutes = sum(int((datetime.combine(row.service_date, row.end_time) - datetime.combine(row.service_date, row.start_time)).total_seconds() / 60) for row in schedules)
        completed_minutes = sum(int((datetime.combine(row.service_date, row.end_time) - datetime.combine(row.service_date, row.start_time)).total_seconds() / 60) for row in schedules if row.status == "已簽退")
        account_username = setting_value("employee_account", str(employee.id), employee.code)
        return render_template(
            "employee_detail.html", employee=employee, schedules=schedules, schedule_by_date=schedule_by_date,
            calendar_weeks=Calendar(firstweekday=6).monthdatescalendar(month_start.year, month_start.month),
            month_start=month_start, view_month=view_month, scheduled_hours=scheduled_minutes / 60,
            completed_hours=completed_minutes / 60,
            active_tab=(request.args.get("tab", "basic") if request.args.get("tab", "basic") in {
                "basic", "schedule", "feedback", "certificate", "payroll", "health", "audit"
            } else "basic"),
            leaves=LeaveRecord.query.filter_by(employee_id=employee.id).order_by(LeaveRecord.start_date.desc()).all(),
            certificates=Certificate.query.filter_by(employee_id=employee.id).order_by(Certificate.expires_on.desc()).all(),
            health=HealthRecord.query.filter_by(employee_id=employee.id).filter(HealthRecord.record_type.in_(["temperature", "體溫"])).order_by(HealthRecord.recorded_on.desc()).all(),
            logs=detail_history(employee) if request.args.get("tab")=="audit" else [],
            feedback=SatisfactionFeedback.query.filter_by(employee_id=employee.id).order_by(SatisfactionFeedback.recorded_on.desc()).all(),
            clients=Client.query.order_by(Client.name).all(),
            today=date.today(), supervisors=[name for name in active_supervisor_names() if name != employee.name],
            supervision_counts=supervision_assignment_counts(employee.name),
            account_user=User.query.filter_by(username=account_username).first(), account_username=account_username,
            employee_extra=_employee_extra(employee.id),
            courses=course_data(employee.id),
            certificate_edit=Certificate.query.filter_by(id=safe_int(request.args.get("certificate_edit")), employee_id=employee.id).first() if request.args.get("certificate_edit") else None,
            feedback_edit=SatisfactionFeedback.query.filter_by(id=safe_int(request.args.get("feedback_edit")), employee_id=employee.id).first() if request.args.get("feedback_edit") else None,
        )

    @app.post("/employees/<int:item_id>/account")
    @login_required
    @admin_required
    def employee_account(item_id: int):
        employee = db.get_or_404(Employee, item_id)
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirmation = request.form.get("password_confirmation", "")
        if not re.fullmatch(r"[A-Za-z0-9._-]{3,80}", username):
            raise ValueError("登入帳號需為 3–80 個英數字，可使用句點、底線或連字號。")
        if len(password) < 8:
            raise ValueError("密碼至少需要 8 個字元。")
        if password != confirmation:
            raise ValueError("兩次輸入的密碼不一致。")
        mapped_username = setting_value("employee_account", str(employee.id), "")
        user = User.query.filter_by(username=username).first()
        if user and mapped_username != username and user.name != employee.name:
            raise ValueError("這個登入帳號已由其他人使用。")
        created = user is None
        if not user:
            user = User(username=username, name=employee.name, role=(employee.role or "居服員").split()[0], active=True)
        user.name = employee.name
        user.active = request.form.get("active") == "on"
        user.set_password(password)
        db.session.add(user)
        save_setting("employee_account", str(employee.id), username)
        log_action("員工帳號", "建立" if created else "重設密碼", employee.name)
        db.session.commit()
        flash("登入帳號已建立。" if created else "登入密碼與帳號狀態已更新。", "success")
        return redirect(url_for("employee_detail", item_id=item_id))

    @app.post("/employees/<int:item_id>/transfer-supervision")
    @login_required
    @admin_required
    def employee_transfer_supervision(item_id: int):
        employee = db.get_or_404(Employee, item_id)
        target = request.form.get("target_supervisor", "").strip()
        counts = transfer_supervision_assignments(employee.name, target)
        total = sum(counts.values())
        log_action("員工", "主責轉換", f"{employee.name} → {target}（{total}筆）")
        db.session.commit()
        flash(f"已將 {total} 筆主責／副督導指派轉交給「{target}」。", "success")
        return redirect(url_for("employee_detail", item_id=item_id))

    @app.route("/employees/<int:item_id>/documents/<kind>", methods=["GET", "POST"])
    @login_required
    def employee_documents(item_id: int, kind: str):
        employee = db.session.get(Employee, item_id) or abort(404)
        if kind not in EMPLOYEE_DOCUMENT_KINDS:
            abort(404)
        form_fields = EMPLOYEE_DOCUMENT_FIELDS.get(kind, [])
        if request.method == "POST":
            upload = request.files.get("attachment")
            attachment_data = upload.read() if upload and upload.filename else None
            if attachment_data and len(attachment_data) > 10 * 1024 * 1024:
                flash("附件不可超過 10 MB。", "error")
                return redirect(url_for("employee_documents", item_id=item_id, kind=kind))
            field_values = tocc_values(form_fields) if kind=="tocc-record" else {field[0]: request.form.get(field[0], "").strip() for field in form_fields}
            notes = request.form.get("content", "").strip()
            content = json.dumps({"fields": field_values, "notes": notes}, ensure_ascii=False) if form_fields else notes
            document_id = safe_int(request.form.get("document_id"))
            row = EntityDocument.query.filter_by(id=document_id, entity_type="employee", entity_id=item_id, kind=kind).first() if document_id else None
            verb = "更新" if row else "新增"
            row = row or EntityDocument(
                entity_type="employee", entity_id=item_id, kind=kind,
                title=request.form.get("title", "").strip() or EMPLOYEE_DOCUMENT_KINDS[kind],
                recorded_on=parse_date(request.form.get("recorded_on"), date.today()),
                status=request.form.get("status", "完成"),
                content=content,
                attachment_name=upload.filename if upload and upload.filename else "",
                attachment_type=upload.mimetype if upload and upload.filename else "",
                attachment_data=attachment_data,
                created_by=current_user.name,
            )
            row.title = request.form.get("title", "").strip() or EMPLOYEE_DOCUMENT_KINDS[kind]
            row.recorded_on = parse_date(request.form.get("recorded_on"), date.today())
            row.status = request.form.get("status", "完成")
            row.content = content
            if attachment_data is not None:
                row.attachment_name = upload.filename if upload and upload.filename else ""
                row.attachment_type = upload.mimetype if upload and upload.filename else ""
                row.attachment_data = attachment_data
            db.session.add(row)
            log_action(EMPLOYEE_DOCUMENT_KINDS[kind], verb, employee.name)
            db.session.commit()
            flash("紀錄已儲存。", "success")
            return redirect(url_for("employee_documents", item_id=item_id, kind=kind))
        rows = EntityDocument.query.filter_by(entity_type="employee", entity_id=item_id, kind=kind).order_by(EntityDocument.recorded_on.desc(), EntityDocument.id.desc()).all()
        document_data = {row.id: _document_payload(row.content) for row in rows}
        edit_row = EntityDocument.query.filter_by(id=safe_int(request.args.get("edit")), entity_type="employee", entity_id=item_id, kind=kind).first() if request.args.get("edit") else None
        if kind == "tocc-record":
            return tocc_view(employee, "employee", rows, edit_row, form_fields)
        if request.args.get("export")=="report" and kind=="performance-review":
            return detail_export(kind,EMPLOYEE_DOCUMENT_KINDS[kind],rows,form_fields)
        return render_template("entity_documents.html", health_footprints=HealthRecord.query.filter_by(record_type="footprint",employee_id=item_id).order_by(HealthRecord.recorded_on.desc()).all() if kind=="footprint" else [], entity=employee, entity_type="employee", kind=kind, kind_label=EMPLOYEE_DOCUMENT_KINDS[kind], rows=rows, document_data=document_data, form_fields=form_fields, edit_row=edit_row, edit_payload=_document_payload(edit_row.content) if edit_row else {}, back_url=url_for("employee_detail", item_id=item_id), today=date.today().isoformat())

    @app.get("/documents/<int:item_id>/download")
    @login_required
    def entity_document_download(item_id: int):
        row = db.session.get(EntityDocument, item_id) or abort(404)
        if not row.attachment_data:
            abort(404)
        return send_file(io.BytesIO(row.attachment_data), mimetype=row.attachment_type or "application/octet-stream", as_attachment=True, download_name=row.attachment_name or "attachment")

    @app.post("/documents/<int:item_id>/delete")
    @login_required
    def entity_document_delete(item_id: int):
        row = db.session.get(EntityDocument, item_id) or abort(404)
        entity_type, entity_id, kind = row.entity_type, row.entity_id, row.kind
        db.session.delete(row)
        db.session.commit()
        flash("紀錄已刪除。", "success")
        endpoint = "client_documents" if entity_type == "client" else "employee_documents"
        return redirect(url_for(endpoint, item_id=entity_id, kind=kind))

    @app.post("/employees/<int:item_id>/resign")
    @login_required
    @admin_required
    def employee_resign(item_id: int):
        employee = db.get_or_404(Employee, item_id)
        assignments = supervision_assignment_counts(employee.name)
        assignment_total = sum(assignments.values())
        transfer_to = request.form.get("target_supervisor", "").strip()
        if assignment_total and not transfer_to:
            flash(f"這位員工仍負責 {assignment_total} 筆個案或員工指派，請先選擇接任督導。", "error")
            return redirect(url_for("employee_detail", item_id=item_id))
        if assignment_total:
            transfer_supervision_assignments(employee.name, transfer_to)
        employee.status = "離職"
        if employee.profile:
            employee.profile.leave_date = parse_date(request.form.get("leave_date"), employee.profile.leave_date or date.today())
            if employee.profile.leave_date and employee.hire_date and employee.profile.leave_date < employee.hire_date:
                raise ValueError("離職日不可早於到職日。")
        log_action("員工", "離職", employee.name)
        db.session.commit()
        message = "員工已設為離職，歷史班表、差勤與服務資料已保留。"
        if assignment_total:
            message += f" 同時已將 {assignment_total} 筆督導指派轉交給「{transfer_to}」。"
        flash(message, "success")
        return redirect(url_for("employees"))

    @app.post("/employees/<int:item_id>/delete")
    @login_required
    @admin_required
    def employee_delete(item_id: int):
        employee = db.get_or_404(Employee, item_id)
        schedule_ids = [row.id for row in Schedule.query.filter_by(employee_id=item_id).all()]
        linked_counts = {
            "班表": len(schedule_ids),
            "服務紀錄": ServiceRecord.query.filter_by(employee_id=item_id).count(),
            "請假紀錄": LeaveRecord.query.filter_by(employee_id=item_id).count(),
            "證書": Certificate.query.filter_by(employee_id=item_id).count(),
            "差勤紀錄": Attendance.query.filter_by(employee_id=item_id).count(),
            "服務區域指派": EmployeeShiftAssignment.query.filter_by(employee_id=item_id).count(),
            "訪視紀錄": VisitRecord.query.filter_by(employee_id=item_id).count(),
            "防疫紀錄": HealthRecord.query.filter_by(employee_id=item_id).count(),
            "滿意度紀錄": SatisfactionFeedback.query.filter_by(employee_id=item_id).count(),
        }
        summary = "、".join(f"{label}{count}筆" for label, count in linked_counts.items() if count) or "沒有關聯紀錄"
        EntityDocument.query.filter_by(entity_type="employee", entity_id=item_id).delete(synchronize_session=False)
        ExternalRecord.query.filter_by(entity_type="employee", entity_id=item_id).delete(synchronize_session=False)
        ServiceRecord.query.filter_by(employee_id=item_id).delete(synchronize_session=False)
        if schedule_ids:
            series_ids = [row.series_id for row in ScheduleOccurrence.query.filter(ScheduleOccurrence.schedule_id.in_(schedule_ids)).all()]
            ScheduleOccurrence.query.filter(ScheduleOccurrence.schedule_id.in_(schedule_ids)).delete(synchronize_session=False)
            ScheduleServiceItem.query.filter(ScheduleServiceItem.schedule_id.in_(schedule_ids)).delete(synchronize_session=False)
            ScheduleStatusHistory.query.filter(ScheduleStatusHistory.schedule_id.in_(schedule_ids)).delete(synchronize_session=False)
            Schedule.query.filter(Schedule.id.in_(schedule_ids)).delete(synchronize_session=False)
            if series_ids:
                ScheduleSeries.query.filter(ScheduleSeries.id.in_(series_ids), ~ScheduleSeries.occurrences.any()).delete(synchronize_session=False)
        LeaveRecord.query.filter_by(employee_id=item_id).delete(synchronize_session=False)
        Certificate.query.filter_by(employee_id=item_id).delete(synchronize_session=False)
        Attendance.query.filter_by(employee_id=item_id).delete(synchronize_session=False)
        EmployeeShiftAssignment.query.filter_by(employee_id=item_id).delete(synchronize_session=False)
        VisitRecord.query.filter_by(employee_id=item_id).delete(synchronize_session=False)
        HealthRecord.query.filter_by(employee_id=item_id).delete(synchronize_session=False)
        SatisfactionFeedback.query.filter_by(employee_id=item_id).delete(synchronize_session=False)
        name = employee.name
        AppSetting.query.filter(AppSetting.section=="detail-audit",AppSetting.value.startswith(f'["employee", {employee.id}, ')).delete(synchronize_session=False)
        db.session.delete(employee)
        log_action("員工", "刪除員工", f"{name}（{summary}）")
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            flash("刪除失敗，資料尚未變更；請查看系統日誌。", "error")
            return redirect(url_for("employee_detail", item_id=item_id))
        flash(f"員工已刪除（{summary}）。", "success")
        return redirect(url_for("employees"))

    @app.route("/schedules")
    @login_required
    def schedules():
        requested_day = parse_date(request.args.get("week"), date.today())
        start = requested_day - timedelta(days=(requested_day.weekday() + 1) % 7)
        week_days = [start + timedelta(days=i) for i in range(7)]
        end = start + timedelta(days=7)
        query = (Schedule.query.join(Employee).join(Client).join(ServiceItem)
                 .outerjoin(EmployeeProfile, EmployeeProfile.employee_id == Employee.id)
                 .outerjoin(ClientProfile, ClientProfile.client_id == Client.id)
                 .filter(Schedule.service_date >= start, Schedule.service_date < end))
        if request.args.get("client_id"):
            query = query.filter(Schedule.client_id == safe_int(request.args.get("client_id")))
        if request.args.get("employee_id"):
            query = query.filter(Schedule.employee_id == safe_int(request.args.get("employee_id")))
        if request.args.get("status"):
            query = query.filter(Schedule.status == request.args.get("status"))
        if request.args.get("client_supervisor"):
            query = query.filter(Client.main_supervisor.contains(request.args.get("client_supervisor")))
        if request.args.get("employee_supervisor"):
            query = query.filter(Employee.supervisor.contains(request.args.get("employee_supervisor")))
        if request.args.get("category"):
            query = query.filter(Employee.category == request.args.get("category"))
        if request.args.get("gender"):
            query = query.filter(Employee.gender.in_({"男性": ["男性", "男"], "女性": ["女性", "女"]}.get(request.args.get("gender"), [request.args.get("gender")])))
        if request.args.get("city"):
            query = query.filter(ClientProfile.city == request.args.get("city"))
        if request.args.get("district"):
            query = query.filter(ClientProfile.district == request.args.get("district"))
        if request.args.get("service_code"):
            query = query.filter(ServiceItem.code.contains(request.args.get("service_code")))
        other_filter = request.args.get("other_filter", "").strip()
        if other_filter == "缺服務紀錄":
            query = query.filter(~Schedule.id.in_(db.session.query(ServiceRecord.schedule_id).filter(ServiceRecord.schedule_id.isnot(None))))
        elif other_filter in {"案主未簽名", "居服員未簽名", "未填寫個案身心狀態或服務執行概況"}:
            # The current data source has no separate signature columns. Imported records use
            # the service-note field as the completion marker, so an empty note is the closest
            # faithful equivalent until those upstream fields are available.
            completed_with_notes = db.session.query(ServiceRecord.schedule_id).filter(
                ServiceRecord.schedule_id.isnot(None), ServiceRecord.notes.isnot(None), ServiceRecord.notes != ""
            )
            query = query.filter(~Schedule.id.in_(completed_with_notes))
        rows = query.order_by(Schedule.service_date, Schedule.start_time).all()
        grouped = {}
        pending_grouped = {}
        for row in rows:
            duration_minutes = int((datetime.combine(row.service_date, row.end_time) - datetime.combine(row.service_date, row.start_time)).total_seconds() / 60)
            if duration_minutes <= 0:
                duration_minutes += 24 * 60
            row.duration_minutes = duration_minutes
            hours, minutes = divmod(duration_minutes, 60)
            row.duration_label = f"{hours}時{minutes}分" if hours and minutes else (f"{hours}時" if hours else f"{minutes}分")
            if row.status in {"請假申請中", "居服員請假無代"}:
                pending_grouped.setdefault(row.service_date, []).append(row)
            else:
                grouped.setdefault((row.employee_id, row.service_date), []).append(row)
        all_visible_employees = sorted({row.employee for row in rows}, key=lambda employee: employee.id)
        employee_stats = {}
        for employee in all_visible_employees:
            employee_rows = [row for row in rows if row.employee_id == employee.id]
            scheduled_minutes = sum(row.duration_minutes for row in employee_rows)
            completed_minutes = sum(row.duration_minutes for row in employee_rows if row.status == "已簽退")
            employee_stats[employee.id] = {
                "scheduled": scheduled_minutes / 60,
                "completed": completed_minutes / 60,
                "maximum": employee.profile.weekly_hours if employee.profile else 40,
            }
        daily_stats = []
        for current_day in week_days:
            day_rows = [row for row in rows if row.service_date == current_day]
            minutes = sum(row.duration_minutes for row in day_rows)
            daily_stats.append({
                "hours": minutes / 60,
                "clients": len({row.client_id for row in day_rows}),
                "services": len(day_rows),
                "employees": len({row.employee_id for row in day_rows}),
            })
        page_size = 10
        page_count = max(1, (len(all_visible_employees) + page_size - 1) // page_size)
        current_page = min(max(safe_int(request.args.get("page"), 1), 1), page_count)
        visible_employees = all_visible_employees[(current_page - 1) * page_size:current_page * page_size]
        page_args = request.args.to_dict()
        pagination_links = []
        for page_number in range(1, page_count + 1):
            pagination_links.append((page_number, url_for("schedules", **{**page_args, "page": page_number})))
        day_events = {}
        for event in CalendarEvent.query.filter(CalendarEvent.event_date >= start, CalendarEvent.event_date < end).order_by(CalendarEvent.event_date).all():
            day_events.setdefault(event.event_date, []).append(event.title)
        supervisors = sorted({value for value, in db.session.query(Employee.supervisor).filter(Employee.supervisor != "").distinct().all() if value})
        client_supervisors = sorted({value for value, in db.session.query(Client.main_supervisor).filter(Client.main_supervisor != "").distinct().all() if value})
        categories = sorted({value for value, in db.session.query(Employee.category).filter(Employee.category != "").distinct().all() if value})
        cities = sorted({value for value, in db.session.query(ClientProfile.city).filter(ClientProfile.city != "").distinct().all() if value})
        districts = sorted({value for value, in db.session.query(ClientProfile.district).filter(ClientProfile.district != "").distinct().all() if value})
        return render_template("schedules.html", schedules=rows, grouped=grouped, pending_grouped=pending_grouped,
                               visible_employees=visible_employees,
                               employee_stats=employee_stats, daily_stats=daily_stats, week_days=week_days, week_start=start,
                               week_end=week_days[-1], clients=Client.query.order_by(Client.id).all(),
                               employees=Employee.query.filter(Employee.status == "在職").order_by(Employee.id).all(),
                               items=ServiceItem.query.filter_by(active=True).order_by(ServiceItem.code).all(),
                               supervisors=supervisors, client_supervisors=client_supervisors, categories=categories,
                               cities=cities, districts=districts, today=date.today(), day_events=day_events,
                               current_page=current_page, page_count=page_count, pagination_links=pagination_links,
                               previous_week=start - timedelta(days=7), next_week=start + timedelta(days=7))

    @app.post("/schedules/batch")
    @login_required
    def schedules_batch():
        service_date = parse_date(request.form.get("service_date") or request.form.get("start_date"))
        end_date = parse_date(request.form.get("end_date"), service_date)
        action = request.form.get("action")
        client_id = safe_int(request.form.get("client_id"))
        employee_id = safe_int(request.form.get("employee_id"))
        fallback = url_for("schedules", week=service_date or date.today())
        return_to = safe_schedule_return(request.form.get("return_to"), fallback)
        if not service_date or not end_date or end_date < service_date:
            flash("請指定有效的操作日期區間。", "error")
            return redirect(return_to)
        whole_day_confirmed = request.form.get("confirm_all") == "1"
        if not client_id and not employee_id and not (action == "delete" and whole_day_confirmed):
            flash("批次操作必須指定個案或服務人員，不能只用日期異動全機構班表。", "error")
            return redirect(return_to)
        query = Schedule.query.filter(Schedule.service_date >= service_date, Schedule.service_date <= end_date)
        if client_id:
            query = query.filter(Schedule.client_id == client_id)
        if employee_id:
            query = query.filter(Schedule.employee_id == employee_id)
        rows = query.all()
        if any(month_is_closed(row.service_date) for row in rows):
            flash("操作區間包含已關帳月份，不能異動班表。", "error")
            return redirect(return_to)
        if action == "client_leave":
            for row in rows:
                set_schedule_status(row, "案主請假")
            message = f"已將 {len(rows)} 筆班表標記為案主請假。"
        elif action == "client_leave_revoke":
            changed = [row for row in rows if row.status == "案主請假"]
            for row in changed:
                set_schedule_status(row, "尚未執行")
            message = f"已將 {len(changed)} 筆案主請假班表銷假。"
        elif action == "employee_leave":
            for row in rows:
                set_schedule_status(row, "居服員請假無代")
            message = f"已將 {len(rows)} 筆班表標記為居服員請假。"
        elif action == "employee_leave_revoke":
            changed = [row for row in rows if row.status == "居服員請假無代"]
            for row in changed:
                set_schedule_status(row, "尚未執行")
            message = f"已將 {len(changed)} 筆居服員請假班表銷假。"
        elif action == "complete":
            completed = sum(1 for row in rows if complete_schedule(row))
            message = f"已補登完成 {completed} 筆班表。"
        elif action == "delete":
            series_ids = {row.occurrence.series_id for row in rows if row.occurrence}
            for row in rows:
                ServiceRecord.query.filter_by(schedule_id=row.id).delete(synchronize_session=False)
                db.session.delete(row)
            db.session.flush()
            for series_id in series_ids:
                if not ScheduleOccurrence.query.filter_by(series_id=series_id).first():
                    series = db.session.get(ScheduleSeries, series_id)
                    if series:
                        db.session.delete(series)
            message = f"已刪除 {len(rows)} 筆指定範圍班表。"
        else:
            flash("不支援的批次操作。", "error")
            return redirect(url_for("schedules"))
        log_action("排班", "批次操作", f"{service_date}:{action}:{len(rows)}")
        db.session.commit()
        flash(message, "success")
        return redirect(return_to)

    @app.route("/schedules.csv")
    @login_required
    def schedules_csv():
        requested_day = parse_date(request.args.get("week"), date.today())
        start = requested_day - timedelta(days=(requested_day.weekday() + 1) % 7)
        end = start + timedelta(days=7)
        query = (Schedule.query.join(Employee).join(Client).join(ServiceItem)
                 .outerjoin(EmployeeProfile, EmployeeProfile.employee_id == Employee.id)
                 .outerjoin(ClientProfile, ClientProfile.client_id == Client.id)
                 .filter(Schedule.service_date >= start, Schedule.service_date < end))
        if request.args.get("client_id"):
            query = query.filter(Schedule.client_id == safe_int(request.args.get("client_id")))
        if request.args.get("employee_id"):
            query = query.filter(Schedule.employee_id == safe_int(request.args.get("employee_id")))
        if request.args.get("status"):
            query = query.filter(Schedule.status == request.args.get("status"))
        if request.args.get("client_supervisor"):
            query = query.filter(Client.main_supervisor.contains(request.args.get("client_supervisor")))
        if request.args.get("employee_supervisor"):
            query = query.filter(Employee.supervisor.contains(request.args.get("employee_supervisor")))
        if request.args.get("category"):
            query = query.filter(Employee.category == request.args.get("category"))
        if request.args.get("gender"):
            query = query.filter(Employee.gender.in_({"男性": ["男性", "男"], "女性": ["女性", "女"]}.get(request.args.get("gender"), [request.args.get("gender")])))
        if request.args.get("city"):
            query = query.filter(ClientProfile.city == request.args.get("city"))
        if request.args.get("district"):
            query = query.filter(ClientProfile.district == request.args.get("district"))
        if request.args.get("service_code"):
            query = query.filter(ServiceItem.code.contains(request.args.get("service_code")))
        other_filter = request.args.get("other_filter", "").strip()
        if other_filter == "缺服務紀錄":
            query = query.filter(~Schedule.id.in_(db.session.query(ServiceRecord.schedule_id).filter(ServiceRecord.schedule_id.isnot(None))))
        elif other_filter in {"案主未簽名", "居服員未簽名", "未填寫個案身心狀態或服務執行概況"}:
            completed_with_notes = db.session.query(ServiceRecord.schedule_id).filter(
                ServiceRecord.schedule_id.isnot(None), ServiceRecord.notes.isnot(None), ServiceRecord.notes != ""
            )
            query = query.filter(~Schedule.id.in_(completed_with_notes))
        rows = query.order_by(Schedule.service_date, Schedule.start_time).all()
        return csv_response(f"schedule-{start}.csv", ["日期","開始","結束","個案","居服員","服務項目","數量","狀態","備註"], [[r.service_date,r.start_time.strftime("%H:%M"),r.end_time.strftime("%H:%M"),r.client.name,r.employee.name,r.service_item.code,r.quantity,r.status,r.notes] for r in rows])

    @app.post("/schedules/conflicts")
    @login_required
    def schedule_conflicts():
        try:
            first_date = parse_date(request.form.get("service_date"))
            start_time = parse_time(request.form.get("start_time"))
            end_time = parse_time(request.form.get("end_time"))
            if not first_date or not start_time or not end_time or end_time <= start_time:
                return jsonify({"error": "排班日期或時間不正確。"}), 400
            dates = [first_date]
            if request.form.get("schedule_type") == "週期排班" and request.form.get("recurrence_end"):
                recurrence_type = request.form.get("recurrence_type", "weekly")
                recurrence_end = parse_date(request.form.get("recurrence_end"))
                weekdays = sorted({
                    safe_int(value, -1) for value in request.form.getlist("recurrence_weekdays")
                    if safe_int(value, -1) in range(7)
                })
                dates = recurrence_dates(
                    first_date, recurrence_end, recurrence_type,
                    weekdays=weekdays if recurrence_type != "monthly" else None,
                )
        except (TypeError, ValueError):
            return jsonify({"error": "無法檢查排班日期。"}), 400

        employee_id = safe_int(request.form.get("employee_id"))
        client_id = safe_int(request.form.get("client_id"))
        schedule_id = safe_int(request.form.get("schedule_id"))
        conflict_dates = []
        for service_date in dates:
            query = Schedule.query.filter(
                db.or_(Schedule.employee_id == employee_id, Schedule.client_id == client_id),
                Schedule.service_date == service_date,
                Schedule.start_time < end_time,
                Schedule.end_time > start_time,
                Schedule.status.notin_(NON_BLOCKING_SCHEDULE_STATUSES),
            )
            if schedule_id:
                query = query.filter(Schedule.id != schedule_id)
            if query.first():
                conflict_dates.append(service_date.isoformat())
        return jsonify({"has_conflict": bool(conflict_dates), "dates": conflict_dates, "count": len(conflict_dates)})

    @app.route("/schedules/new", methods=["GET", "POST"])
    @app.route("/schedules/<int:item_id>/edit", methods=["GET", "POST"])
    @login_required
    def schedule_form(item_id: Optional[int] = None):
        schedule = (db.session.get(Schedule, item_id) or abort(404)) if item_id else Schedule(
            client_id=safe_int(request.args.get("client_id")) or None,
            employee_id=safe_int(request.args.get("employee_id")) or None,
            service_date=parse_date(request.args.get("service_date"), date.today()),
            start_time=time(9, 0), end_time=time(10, 0), status="尚未執行",
        )
        fallback = url_for("schedules", week=schedule.service_date)
        return_to = safe_schedule_return(request.values.get("return_to"), fallback)
        if request.method == "POST":
            if schedule.id and schedule.status == "已簽退":
                flash("已簽退班表已有服務紀錄，不能再由一般表單編輯。", "error")
                return redirect(return_to)
            schedule_type = request.form.get("schedule_type", "單次排班")
            recurrence_type = request.form.get("recurrence_type", "weekly")
            recurrence_weekday = safe_int(request.form.get("recurrence_weekday"), -1)
            recurrence_weekdays = sorted({
                safe_int(value, -1) for value in request.form.getlist("recurrence_weekdays")
                if safe_int(value, -1) in range(7)
            })
            if not recurrence_weekdays and recurrence_weekday in range(7):
                recurrence_weekdays = [recurrence_weekday]
            first_date = parse_date(request.form.get("service_date"), date.today())
            recurrence_end = parse_date(request.form.get("recurrence_end"))
            start_time = parse_time(request.form.get("start_time"), time(9, 0))
            end_time = parse_time(request.form.get("end_time"), time(10, 0))
            employee_id = safe_int(request.form.get("employee_id"))
            client_id = safe_int(request.form.get("client_id"))
            service_rows, errors = submitted_service_items(request.form)
            employee = db.session.get(Employee, employee_id)
            client = db.session.get(Client, client_id)
            if not employee or employee.status != "在職":
                errors.append("服務人員不存在或不是在職狀態。")
            if not client or client.status != "服務中":
                errors.append("個案不存在或不是服務中狀態。")
            item_map = {row["service_item_id"]: db.session.get(ServiceItem, row["service_item_id"]) for row in service_rows}
            if any(not item or not item.active for item in item_map.values()):
                errors.append("服務項目不存在或已停用。")
            for item_data in service_rows:
                item = item_map.get(item_data["service_item_id"])
                if item and item_data["minutes"] is None:
                    item_data["minutes"] = effective_service_minutes(client_id, item)
            if service_rows:
                try:
                    end_time = plan_service_item_times(start_time, service_rows)
                except ValueError as error:
                    errors.append(str(error))
            if schedule.id:
                dates = [first_date]
            elif schedule_type == "週期排班":
                legacy_repeat = safe_int(request.form.get("repeat_weeks"))
                if recurrence_type not in RECURRENCE_TYPES:
                    errors.append("週期類型不正確。")
                    dates = []
                elif not recurrence_end and legacy_repeat > 0:
                    dates = [first_date + timedelta(days=7 * i) for i in range(min(legacy_repeat, 52))]
                    recurrence_type = "weekly"
                    recurrence_weekday = first_date.weekday()
                    recurrence_weekdays = [recurrence_weekday]
                    recurrence_end = dates[-1]
                elif recurrence_type != "monthly" and not recurrence_weekdays:
                    errors.append("請至少選擇一個週期星期。")
                    dates = []
                elif recurrence_end:
                    try:
                        dates = recurrence_dates(
                            first_date, recurrence_end, recurrence_type,
                            weekdays=recurrence_weekdays if recurrence_type != "monthly" else None,
                        )
                    except ValueError as error:
                        errors.append(str(error))
                        dates = []
                    if not dates:
                        errors.append("週期日期區間沒有可建立的服務日期。")
                else:
                    errors.append("週期排班必須指定結束日期。")
                    dates = []
            else:
                dates = [first_date]
            if any(month_is_closed(service_date) for service_date in dates):
                errors.append("排班日期包含已關帳月份，不能新增或編輯。")
            if client:
                service_end = client.profile.service_end if client.profile else None
                if any((client.service_start and service_date < client.service_start) or (service_end and service_date > service_end) for service_date in dates):
                    errors.append("服務日期必須在個案服務期間內。")
            requested_status = request.form.get("status", "尚未執行")
            allow_overlap = request.form.get("allow_overlap") == "1"
            overlap_dates = []
            if requested_status == "已簽退":
                errors.append("已簽退只能透過補登完成操作設定。")
            elif requested_status not in EDITABLE_SCHEDULE_STATUSES:
                errors.append("排班狀態不正確。")
            for service_date in dates:
                conflict_query = Schedule.query.filter(
                    db.or_(Schedule.employee_id == employee_id, Schedule.client_id == client_id),
                    Schedule.service_date == service_date, Schedule.start_time < end_time, Schedule.end_time > start_time,
                    Schedule.status.notin_(NON_BLOCKING_SCHEDULE_STATUSES),
                )
                if schedule.id:
                    conflict_query = conflict_query.filter(Schedule.id != schedule.id)
                if conflict_query.first():
                    overlap_dates.append(service_date)
                    if not allow_overlap:
                        errors.append(f"{service_date} {start_time.strftime('%H:%M')} 與個案或服務人員既有班表重疊；請確認警示後再決定是否儲存。")
                leave_query = LeaveRecord.query.filter(
                    LeaveRecord.employee_id == employee_id, LeaveRecord.status.in_(["已核准", "同意休假"]),
                    LeaveRecord.start_date <= service_date, LeaveRecord.end_date >= service_date,
                )
                for leave in leave_query.all():
                    timing = leave.timing
                    overlaps = not timing or not timing.start_time or not timing.end_time or (timing.start_time < end_time and timing.end_time > start_time)
                    if (not timing or not timing.revoked_at) and overlaps:
                        errors.append(f"{service_date} 服務人員已有核准請假。")
                        break
            if errors:
                for error in dict.fromkeys(errors):
                    flash(error, "error")
                return redirect(request.url)
            series = None
            if not schedule.id and schedule_type == "週期排班":
                series = ScheduleSeries(
                    start_date=dates[0], end_date=recurrence_end or dates[-1],
                    recurrence_type=recurrence_type,
                    weekday=recurrence_weekdays[0] if recurrence_type != "monthly" else None,
                    weekdays=",".join(str(value) for value in recurrence_weekdays) if recurrence_type != "monthly" else "",
                    interval_weeks=2 if recurrence_type == "biweekly" else 1,
                    occurrence_count=len(dates),
                )
            if series:
                db.session.add(series)
            for idx, service_date in enumerate(dates):
                row = schedule if idx == 0 else Schedule()
                row.client_id = client_id
                row.employee_id = employee_id
                row.service_item_id = service_rows[0]["service_item_id"]
                row.service_date = service_date
                row.start_time = start_time
                row.end_time = end_time
                row.quantity = service_rows[0]["quantity"]
                row.overtime_type = request.form.get("overtime_type", "平日")
                if row.id:
                    set_schedule_status(row, requested_status)
                else:
                    row.status = requested_status
                notes = request.form.get("notes", "").strip()
                is_series = series is not None or row.occurrence is not None or request.form.get("schedule_type") == "週期排班"
                row.notes = ("[週期] " + notes).strip() if is_series and not notes.startswith("[週期]") else notes
                db.session.add(row)
                db.session.flush()
                if row.service_items:
                    row.service_items.clear()
                    db.session.flush()
                for item_data in service_rows:
                    item = item_map[item_data["service_item_id"]]
                    db.session.add(ScheduleServiceItem(
                        schedule=row, service_item_id=item.id, quantity=item_data["quantity"], minutes=item_data["minutes"],
                        start_time=item_data["start_time"], end_time=item_data["end_time"],
                        item_type=item_data["item_type"] or item.item_type, sequence=item_data["sequence"],
                        merge_surcharge=item_data["merge_surcharge"],
                    ))
                if series:
                    db.session.add(ScheduleOccurrence(schedule=row, series=series, sequence=idx))
            log_action("排班", "儲存", f"{dates[0]} x {len(dates)}")
            if overlap_dates:
                log_action("排班", "確認重疊後儲存", f"{len(overlap_dates)} 個日期")
            db.session.commit()
            if overlap_dates:
                flash(f"已依使用者確認儲存；共有 {len(overlap_dates)} 個日期與既有班表重疊。", "warning")
            else:
                flash("排班已儲存。", "success")
            return redirect(return_to)
        form_items = schedule.service_items if schedule.id and schedule.service_items else []
        series = schedule.occurrence.series if schedule.id and schedule.occurrence else None
        items = ServiceItem.query.filter_by(active=True).order_by(ServiceItem.code).all()
        clients = Client.query.filter_by(status="服務中").order_by(Client.name).all()
        selected_client = db.session.get(Client, schedule.client_id) if schedule.client_id else None
        service_time_defaults = {
            item.id: effective_service_minutes(schedule.client_id, item)
            for item in items if schedule.client_id
        }
        return render_template("schedule_form.html", schedule=schedule, form_items=form_items, return_to=return_to,
                               clients=clients, selected_client=selected_client,
                               employees=Employee.query.filter(Employee.status == "在職").order_by(Employee.name).all(),
                               items=items, service_time_defaults=service_time_defaults, series=series)

    @app.post("/schedules/<int:item_id>/complete")
    @login_required
    def schedule_complete(item_id: int):
        schedule = db.session.get(Schedule, item_id) or abort(404)
        return_to = safe_schedule_return(request.form.get("return_to"), url_for("schedules", week=schedule.service_date))
        if month_is_closed(schedule.service_date):
            flash("該月份已關帳，不能補登完成。", "error")
            return redirect(return_to)
        if ServiceRecord.query.filter_by(schedule_id=schedule.id).first():
            flash("此班表已建立服務紀錄，無法重複補登。", "error")
            return redirect(return_to)
        if not complete_schedule(schedule):
            flash("請假或服務未遇班表不能補登完成。", "error")
            return redirect(return_to)
        log_action("排班", "補登簽退", str(schedule.id))
        db.session.commit()
        flash("已補登簽退並建立服務紀錄。", "success")
        return redirect(return_to)

    @app.post("/schedules/<int:item_id>/delete")
    @login_required
    def schedule_delete(item_id: int):
        schedule = db.session.get(Schedule, item_id) or abort(404)
        service_date = schedule.service_date
        return_to = safe_schedule_return(request.form.get("return_to"), url_for("schedules", week=service_date))
        if month_is_closed(service_date):
            flash("該月份已關帳，不能刪除班表。", "error")
            return redirect(return_to)
        if ServiceRecord.query.filter_by(schedule_id=schedule.id).first():
            flash("已完成的班表已有服務紀錄，請先執行正式沖銷流程，不可直接刪除。", "error")
            return redirect(return_to)
        series = schedule.occurrence.series if schedule.occurrence else None
        log_action("排班", "刪除", str(schedule.id))
        db.session.delete(schedule)
        db.session.flush()
        if series and not ScheduleOccurrence.query.filter_by(series_id=series.id).first():
            db.session.delete(series)
        db.session.commit()
        flash("排班已刪除。", "success")
        return redirect(return_to)

    @app.route("/records")
    @login_required
    def records():
        rows = ServiceRecord.query.order_by(ServiceRecord.service_date.desc()).all()
        return render_template("records.html", records=rows)

    @app.post("/clients/<int:item_id>/service-records/delete")
    @login_required
    @admin_required
    def client_service_records_delete(item_id: int):
        client = db.get_or_404(Client, item_id)
        ids = [safe_int(value) for value in request.form.getlist("selected") if safe_int(value)]
        rows = ServiceRecord.query.filter(ServiceRecord.client_id == item_id, ServiceRecord.id.in_(ids)).all() if ids else []
        if not rows:
            flash("請先選擇要刪除的服務紀錄。", "error")
            return redirect(url_for("client_detail", item_id=item_id, tab="records"))
        schedule_ids = {row.schedule_id for row in rows if row.schedule_id}
        for row in rows:
            db.session.delete(row)
        db.session.flush()
        for schedule_id in schedule_ids:
            schedule = db.session.get(Schedule, schedule_id)
            if schedule and not ServiceRecord.query.filter_by(schedule_id=schedule_id).first():
                set_schedule_status(schedule, "尚未執行")
        log_action("服務紀錄", "批次刪除", f"{client.name}:{len(rows)}筆")
        db.session.commit()
        flash(f"已刪除 {len(rows)} 筆服務紀錄；對應班表已恢復為尚未執行。", "success")
        return redirect(url_for("client_detail", item_id=item_id, tab="records"))

    @app.route("/service-items", defaults={"section": "self-pay"}, methods=["GET", "POST"])
    @app.route("/service-items/<section>", methods=["GET", "POST"])
    @login_required
    def service_items(section: str):
        if section not in {"self-pay", "a-code"}: abort(404)
        if request.method == "POST":
            if section == "a-code":
                upload = request.files.get("roster")
                if not upload or not upload.filename:
                    raise ValueError("請選擇 CSV 清冊檔案。")
                raw = upload.read(5 * 1024 * 1024 + 1)
                if len(raw) > 5 * 1024 * 1024:
                    raise ValueError("A 碼清冊不可超過 5 MB。")
                try:
                    content = raw.decode("utf-8-sig")
                except UnicodeDecodeError:
                    content = raw.decode("big5")
                reader = csv.DictReader(io.StringIO(content))
                if not reader.fieldnames:
                    raise ValueError("CSV 缺少標題列。")
                aliases = {
                    "code": ["code", "項目代碼", "服務代碼", "碼別"], "name": ["name", "項目名稱", "服務名稱"],
                    "minutes": ["minutes", "服務時間", "分鐘"], "price": ["price", "單價", "費用"],
                }
                fields = {key: next((name for name in names if name in reader.fieldnames), "") for key, names in aliases.items()}
                if not fields["code"] or not fields["name"]:
                    raise ValueError("CSV 必須包含服務代碼與服務名稱欄位。")
                imported, errors = 0, []
                for line_no, values in enumerate(reader, start=2):
                    code = (values.get(fields["code"]) or "").strip()
                    name = (values.get(fields["name"]) or "").strip()
                    if not code or not name:
                        errors.append(f"第 {line_no} 列缺少代碼或名稱")
                        continue
                    if request.form.get("code_type") == "A碼" and not code.upper().startswith("A"):
                        continue
                    item = ServiceItem.query.filter_by(code=code).first() or ServiceItem(code=code)
                    item.name = name
                    item.item_type = "補助"
                    item.unit_minutes = max(1, safe_int(values.get(fields["minutes"]), item.unit_minutes or 30)) if fields["minutes"] else (item.unit_minutes or 30)
                    item.price = max(0, safe_int(values.get(fields["price"]), item.price or 0)) if fields["price"] else (item.price or 0)
                    item.active = True
                    db.session.add(item)
                    imported += 1
                message = f"匯入 {imported} 筆" + (f"；{len(errors)} 筆錯誤：" + "、".join(errors[:10]) if errors else "")
                row = ACodeUpdate(client_category=request.form.get("client_category", "居服"), year_month=request.form.get("year_month", date.today().strftime("%Y-%m")), code_type=request.form.get("code_type", "全部"), file_name=upload.filename, error_message=message)
                db.session.add(row); log_action("A碼清冊", "匯入", f"{row.year_month}:{imported}筆")
            else:
                item_id = safe_int(request.form.get("item_id")); item = db.session.get(ServiceItem, item_id) if item_id else ServiceItem()
                if item_id and (not item or item.item_type != "自費"):
                    abort(404)
                submitted_code = request.form["code"].strip()
                # Luna's self-pay list omits the internal "-1" suffix also used by its service-time table.
                item.code = item.code if item_id and item.code.endswith("-1") and submitted_code == item.code[:-2] else submitted_code
                item.name = request.form["name"].strip(); item.item_type = request.form.get("item_type", "自費")
                item.unit_minutes = max(1, safe_int(request.form.get("unit_minutes"), 30)); item.price = max(0, safe_int(request.form.get("price"))); item.active = request.form.get("active") == "on"
                db.session.add(item); db.session.flush(); profile = item.profile or ServiceItemProfile(service_item_id=item.id)
                profile.description = request.form.get("description", ""); profile.service_category = request.form.get("service_category", "居家服務"); db.session.add(profile)
                log_action("服務項目", "編輯" if item_id else "新增", item.code)
            db.session.commit()
            flash("服務項目已儲存。", "success")
            return redirect(url_for("service_items", section=section))
        items = ServiceItem.query.filter(ServiceItem.item_type == "自費").order_by(ServiceItem.code).all()
        edit_row = db.session.get(ServiceItem, safe_int(request.args.get("edit"))) if request.args.get("edit") else None
        return render_template("service_items.html", section=section, items=items, edit_row=edit_row,
                               updates=ACodeUpdate.query.order_by(ACodeUpdate.created_at.desc()).all(), today=date.today())

    @app.post("/service-items/delete-selected")
    @login_required
    @admin_required
    def service_items_delete_selected():
        ids = [safe_int(value) for value in request.form.getlist("selected") if safe_int(value)]
        deleted = 0
        for item in ServiceItem.query.filter(ServiceItem.id.in_(ids)).all() if ids else []:
            if Schedule.query.filter_by(service_item_id=item.id).first() or ScheduleServiceItem.query.filter_by(service_item_id=item.id).first() or ServiceRecord.query.filter_by(service_item_id=item.id).first(): item.active = False
            else: db.session.delete(item)
            deleted += 1
        log_action("服務項目", "批次刪除/停用", str(deleted)); db.session.commit(); flash(f"已處理 {deleted} 筆服務項目。", "success")
        return redirect(url_for("service_items", section="self-pay"))

    @app.post("/service-items/<int:item_id>/delete")
    @login_required
    @admin_required
    def service_item_delete(item_id: int):
        item = db.get_or_404(ServiceItem, item_id)
        if Schedule.query.filter_by(service_item_id=item.id).first() or ScheduleServiceItem.query.filter_by(service_item_id=item.id).first() or ServiceRecord.query.filter_by(service_item_id=item.id).first():
            item.active = False
            flash("此項目已有班表或服務紀錄，已改為停用。", "success")
        else:
            db.session.delete(item)
            flash("服務項目已刪除。", "success")
        log_action("服務項目", "刪除/停用", item.code)
        db.session.commit()
        return redirect(url_for("service_items"))

    @app.route("/messages", defaults={"section": "mine"}, methods=["GET", "POST"])
    @app.route("/messages/<section>", methods=["GET", "POST"])
    @login_required
    def messages(section: str):
        sections = {"mine", "leave", "announcement", "system"}
        if section not in sections:
            abort(404)
        if section == "system" and current_user.role != "管理員":
            flash("系統訊息管理限管理員使用。", "error")
            return redirect(url_for("messages", section="mine"))
        if request.method == "POST":
            title = request.form.get("title", "").strip()
            body = request.form.get("body", "").strip()
            message_type = request.form.get("message_type", "員工訊息")
            recipient = request.form.get("recipient", "全部")
            allowed_types = {"員工公告", "員工訊息", "請假訊息", "個案/家屬訊息", "系統公告"}
            allowed_recipients = {"全部", *[employee.name for employee in Employee.query.all()]}
            if not title or not body:
                raise ValueError("訊息標題與內容都必須填寫。")
            if message_type not in allowed_types:
                raise ValueError("訊息種類不正確。")
            if recipient not in allowed_recipients:
                raise ValueError("找不到指定的訊息接收者。")
            if current_user.role != "管理員" and message_type in {"員工公告", "系統公告"}:
                abort(403)
            msg = Message(title=title, body=body, message_type=message_type, recipient=recipient, created_by=current_user.name)
            db.session.add(msg)
            log_action("訊息", "新增", msg.title)
            db.session.commit()
            flash("訊息已送出。", "success")
            return redirect(url_for("messages", section=section))
        period = request.args.get("period", "week")
        query = Message.query
        if section == "mine":
            query = query.filter(Message.recipient.in_(["全部", current_user.name]))
        elif current_user.role != "管理員":
            query = query.filter(
                (Message.recipient.in_(["全部", current_user.name])) | (Message.created_by == current_user.name)
            )
        if period != "all":
            query = query.filter(Message.created_at >= datetime.utcnow() - timedelta(days={"week": 7, "month": 31, "quarter": 93, "half": 186}.get(period, 7)))
        if section == "leave":
            query = query.filter(Message.message_type == "請假訊息")
        elif section == "announcement":
            query = query.filter(Message.message_type.in_(["系統公告", "員工公告"]))
        message_type = request.args.get("message_type", "")
        if message_type:
            query = query.filter(Message.message_type == message_type)
        read_ids = {safe_int(x) for x in setting_value("messages", f"read:{current_user.id}", "").split(",") if safe_int(x)}
        read_filter = request.args.get("read_status", "")
        rows = query.order_by(Message.created_at.desc()).all()
        if read_filter == "已讀": rows = [row for row in rows if row.id in read_ids]
        if read_filter == "未讀": rows = [row for row in rows if row.id not in read_ids]
        return render_template("messages.html", messages=rows, employees=Employee.query.order_by(Employee.name).all(),
                               read_ids=read_ids, period=period, message_type=message_type, section=section, read_filter=read_filter)

    @app.post("/messages/<int:item_id>/read")
    @login_required
    def message_read(item_id: int):
        row = db.get_or_404(Message, item_id)
        if row.recipient not in {"全部", current_user.name} and current_user.role != "管理員":
            abort(403)
        read_ids = {safe_int(x) for x in setting_value("messages", f"read:{current_user.id}", "").split(",") if safe_int(x)}
        read_ids.add(item_id)
        save_setting("messages", f"read:{current_user.id}", ",".join(map(str, sorted(read_ids))))
        db.session.commit()
        return redirect(request.referrer or url_for("messages"))

    @app.post("/messages/<section>/bulk")
    @login_required
    def messages_bulk(section: str):
        if section not in {"mine", "leave", "announcement", "system"}:
            abort(404)
        ids = {safe_int(value) for value in request.form.getlist("selected") if safe_int(value)}
        action = request.form.get("action", "read")
        if not ids:
            flash("請先勾選要處理的訊息。", "error")
            return redirect(url_for("messages", section=section))
        rows = Message.query.filter(Message.id.in_(ids)).all()
        if action == "delete":
            if current_user.role != "管理員" or section != "system":
                abort(403)
            for row in rows:
                db.session.delete(row)
            log_action("訊息", "批次刪除", f"{len(rows)}則")
            db.session.commit()
            flash(f"已刪除 {len(rows)} 則訊息。", "success")
            return redirect(url_for("messages", section=section))
        if action != "read":
            abort(400)
        accessible_ids = {
            row.id for row in rows
            if current_user.role == "管理員" or row.recipient in {"全部", current_user.name}
        }
        read_ids = {safe_int(x) for x in setting_value("messages", f"read:{current_user.id}", "").split(",") if safe_int(x)}
        read_ids.update(accessible_ids)
        save_setting("messages", f"read:{current_user.id}", ",".join(map(str, sorted(read_ids))))
        db.session.commit()
        flash(f"已將 {len(accessible_ids)} 則訊息標示為已讀。", "success")
        return redirect(url_for("messages", section=section))

    @app.post("/messages/<int:item_id>/delete")
    @login_required
    def message_delete(item_id: int):
        if current_user.role != "管理員":
            abort(403)
        row = db.get_or_404(Message, item_id)
        db.session.delete(row)
        log_action("訊息", "刪除", row.title)
        db.session.commit()
        flash("訊息已刪除。", "success")
        return redirect(request.referrer or url_for("messages", section="system"))

    @app.route("/payroll", defaults={"section": "normal"}, methods=["GET", "POST"])
    @app.route("/payroll/<section>", methods=["GET", "POST"])
    @login_required
    def payroll(section: str):
        if section not in {"normal", "month", "hour", "split", "split-aboriginal", "role-split"}: abort(404)
        year_month = request.args.get("year_month", date.today().strftime("%Y-%m"))
        try:
            period_start = datetime.strptime(year_month + "-01", "%Y-%m-%d").date()
        except ValueError:
            raise ValueError("薪資月份格式不正確。")
        period_end = (period_start.replace(day=28) + timedelta(days=4)).replace(day=1)
        if request.method == "POST":
            action = request.form.get("action", "settings")
            if action == "rule":
                item_id = safe_int(request.form.get("item_id")); row = (db.session.get(PayrollSetting, item_id) or abort(404)) if item_id else PayrollSetting()
                row.name = request.form["name"].strip(); row.setting_type = request.form.get("setting_type", "加給"); row.amount = max(0, safe_int(request.form.get("amount"))); row.active = request.form.get("active") == "on"; db.session.add(row); target = row.name
            elif action == "employee":
                employee = db.get_or_404(Employee, safe_int(request.form.get("employee_id")))
                employee.monthly_salary = max(0, safe_int(request.form.get("monthly_salary"), employee.monthly_salary)); employee.hourly_rate = max(0, safe_int(request.form.get("hourly_rate"), employee.hourly_rate)); employee.salary_type = request.form.get("salary_type", employee.salary_type); target = employee.name
            else:
                for key in ["transition_work", "same_address_no_fee"]:
                    if section == "normal":
                        save_setting("payroll", key, "on" if request.form.get(key) == "on" else "off")
                for key, value in request.form.items():
                    if key not in {"action", "transition_work", "same_address_no_fee"}:
                        if key.startswith("split_"):
                            value = str(min(100, max(0, safe_int(value))))
                        save_setting("payroll", key, value)
                target = section
            log_action("薪資設定", "儲存", target)
            db.session.commit()
            flash("薪資設定已儲存。", "success")
            return redirect(url_for("payroll", section=section, year_month=year_month))
        employees = Employee.query.order_by(Employee.name).all()
        records = ServiceRecord.query.filter(ServiceRecord.service_date >= period_start, ServiceRecord.service_date < period_end).all()
        values = {row.key: row.value for row in AppSetting.query.filter_by(section="payroll").all()}
        segments = salary_segments(records, values)
        active_rules = PayrollSetting.query.filter_by(active=True).all()
        allowance = sum(row.amount for row in active_rules if row.setting_type == "加給")
        fixed_deduction = sum(row.amount for row in active_rules if row.setting_type == "預扣")
        insurance = max(0, safe_int(values.get("labor_insurance"))) + max(0, safe_int(values.get("health_insurance")))
        totals = []
        for employee in employees:
            own = [record for record in records if record.employee_id == employee.id]
            mins = sum(record.minutes for record in own)
            service_amount = sum(record.quantity * record.service_item.price for record in own)
            split_amount = sum(round(record.quantity * record.service_item.price * safe_int(values.get(f"split_weekday_{record.service_item_id}"), 60) / 100) for record in own)
            base = salary_base(employee, own, segments)
            deduction = fixed_deduction + insurance
            totals.append({"employee": employee, "hours": round(mins / 60, 2), "service_amount": service_amount,
                           "split_amount": split_amount, "base": base, "allowance": allowance,
                           "deduction": deduction, "amount": max(0, base + allowance - deduction)})
        return render_template("payroll.html", section=section, year_month=year_month, totals=totals, employees=employees, settings=PayrollSetting.query.order_by(PayrollSetting.setting_type, PayrollSetting.name).all(), values=values, items=ServiceItem.query.order_by(ServiceItem.code).all())

    @app.route("/payroll.csv")
    @login_required
    def payroll_csv():
        year_month = request.args.get("year_month", date.today().strftime("%Y-%m"))
        period_start = datetime.strptime(year_month + "-01", "%Y-%m-%d").date()
        period_end = (period_start.replace(day=28) + timedelta(days=4)).replace(day=1)
        records = ServiceRecord.query.filter(ServiceRecord.service_date >= period_start, ServiceRecord.service_date < period_end).all()
        values = {row.key: row.value for row in AppSetting.query.filter_by(section="payroll").all()}
        segments = salary_segments(records, values)
        rules = PayrollSetting.query.filter_by(active=True).all()
        allowance = sum(row.amount for row in rules if row.setting_type == "加給")
        deduction = sum(row.amount for row in rules if row.setting_type == "預扣") + safe_int(values.get("labor_insurance")) + safe_int(values.get("health_insurance"))
        rows = []
        for employee in Employee.query.order_by(Employee.code).all():
            own = [record for record in records if record.employee_id == employee.id]
            minutes = sum(record.minutes for record in own)
            income = sum(record.quantity * record.service_item.price for record in own)
            split = sum(round(record.quantity * record.service_item.price * safe_int(values.get(f"split_weekday_{record.service_item_id}"), 60) / 100) for record in own)
            base = salary_base(employee, own, segments)
            rows.append([employee.code, employee.name, employee.salary_type, round(minutes / 60, 2), income, split, base, allowance, deduction, max(0, base + allowance - deduction)])
        return csv_response(f"payroll-{year_month}.csv", ["員工編號","姓名","薪資類型","服務時數","服務收入","拆帳參考","本薪／時薪小計","加給","預扣與保費","實發金額"], rows)

    @app.post("/payroll/<int:item_id>/toggle")
    @login_required
    @admin_required
    def payroll_toggle(item_id: int):
        row = db.get_or_404(PayrollSetting, item_id)
        row.active = not row.active
        log_action("薪資設定", "啟用" if row.active else "停用", row.name)
        db.session.commit()
        return redirect(request.referrer or url_for("payroll"))

    @app.route("/reports", methods=["GET", "POST"])
    @login_required
    def reports():
        if request.method == "POST":
            report_type = request.form.get("report_type", "個案總表")
            if report_type not in REPORTS:
                abort(400)
            try:
                year_month, values = read_report_form(report_type, request.form)
            except ValueError as error:
                flash(str(error) if str(error).startswith(("請", "喘息", "個案")) else "請確認報表日期。", "error")
                return redirect(url_for("reports", report_type=report_type))
            db.session.add(ReportJob(report_type=report_type, year_month=year_month,
                                     filters=json.dumps(values,ensure_ascii=False), created_by=current_user.name))
            log_action("分析報表", "產生", f"{report_type}:{year_month}")
            db.session.commit()
            return redirect(url_for("reports", report_type=report_type))
        employees = Employee.query.order_by(Employee.code).all()
        jobs = ReportJob.query.order_by(ReportJob.created_at.desc(), ReportJob.id.desc()).all()
        history = []
        for job in jobs:
            values = job_filters(job)
            name = report_filename(job, values) if job.report_type in REPORTS else job.report_type + ".zip"
            history.append((job, name, values, job.created_at + timedelta(hours=8)))
        return render_template("reports.html", history=history,
            report_types=[n for n in REPORTS if n not in EXTRA_REPORTS], extras=EXTRA_REPORTS,
            settings={n:report_settings(n) for n in REPORTS}, employees=employees,
            clients=Client.query.order_by(Client.case_no).all(),
            categories=sorted({v for v, in db.session.query(ClientProfile.category).distinct() if v}),
            worker_categories=sorted({e.category for e in employees if e.category}),
            supervisors=[e.name for e in employees if "督導" in e.role],
            today=date.today(), last_day=monthrange(date.today().year,date.today().month)[1])

    @app.post("/reports/delete-selected")
    @login_required
    def reports_delete_selected():
        ids = [safe_int(value) for value in request.form.getlist("selected") if safe_int(value)]
        count = ReportJob.query.filter(ReportJob.id.in_(ids)).delete(synchronize_session=False) if ids else 0
        log_action("分析報表", "批次刪除", str(count)); db.session.commit(); flash(f"已刪除 {count} 筆報表。", "success")
        return redirect(url_for("reports"))

    @app.route("/reports/jobs/<int:item_id>.csv")
    @login_required
    def report_job_download(item_id: int):
        job = db.get_or_404(ReportJob, item_id)
        try:
            filters = json.loads(job.filters or "{}")
        except json.JSONDecodeError:
            filters = {}
        month_start, month_end = report_period(job, filters)
        if job.report_type in {"班表明細", "員工班表", "個案班表", "排班超過核定數量表"}:
            query = (report_query(Schedule, filters).join(Client).join(Employee).join(ServiceItem)
                     .filter(Schedule.service_date >= month_start, Schedule.service_date < month_end))
            if filters.get("supervisor"):
                query = query.filter(Client.main_supervisor == filters["supervisor"])
            rows = query.order_by(Schedule.service_date, Schedule.start_time, Schedule.id).all()
            return csv_response(f"{job.year_month}-schedules.csv", ["日期","開始","結束","案號","個案","督導","員工","服務項目","數量","狀態","備註"], [[r.service_date,r.start_time,r.end_time,r.client.case_no,r.client.name,r.client.main_supervisor,r.employee.name,r.service_item.code,r.quantity,r.status,r.notes] for r in rows])
        if job.report_type in {"督導訪視紀錄", "督導訪視紀錄總表"}:
            query = report_query(VisitRecord, filters).join(Client).filter(VisitRecord.visit_on >= month_start, VisitRecord.visit_on < month_end)
            if filters.get("supervisor"):
                query = query.filter(Client.main_supervisor == filters["supervisor"])
            rows = query.order_by(VisitRecord.visit_on, VisitRecord.id).all()
            return csv_response(f"{job.year_month}-visits.csv", ["訪視日期","填表日期","案號","個案","督導/訪視人員","訪視類型","地點","主題","內容","追蹤事項","核閱"], [[r.visit_on,r.filled_on,r.client.case_no,r.client.name,r.employee.name if r.employee else r.reviewer,r.visit_type,r.location,r.subject,r.content,r.follow_up,"是" if r.reviewed else "否"] for r in rows])
        if job.report_type in {"防疫紀錄", "防疫紀錄表", "生理量測報表", "員工體溫統計表"}:
            health_query = report_query(HealthRecord, filters).filter(HealthRecord.recorded_on >= month_start, HealthRecord.recorded_on < month_end)
            if job.report_type == "員工體溫統計表":
                health_query = health_query.filter(HealthRecord.record_type.in_(["temperature", "體溫"]))
            elif job.report_type == "生理量測報表":
                health_query = health_query.filter(~HealthRecord.record_type.contains("疫苗"), ~HealthRecord.record_type.contains("COVID"))
            rows = health_query.order_by(HealthRecord.recorded_on, HealthRecord.id).all()
            return csv_response(f"{job.year_month}-health.csv", ["日期","類型","案號","個案","員工","廠牌","數值/劑次","狀態","備註"], [[r.recorded_on,r.record_type,r.client.case_no if r.client else "",r.client.name if r.client else "",r.employee.name if r.employee else "",r.brand,r.value,r.status,r.notes] for r in rows])
        if job.report_type in {"員工足跡紀錄表", "打卡定位月報表"}:
            # 足跡與定位紀錄沿用健康紀錄的可追溯資料欄位；若沒有紀錄，仍提供
            # 員工目前的定位資料，讓報表不會是空白功能。
            rows = report_query(HealthRecord, filters).filter(HealthRecord.recorded_on >= month_start, HealthRecord.recorded_on < month_end, HealthRecord.record_type.contains("足跡")).order_by(HealthRecord.recorded_on, HealthRecord.id).all()
            if rows:
                return csv_response(f"{job.year_month}-employee-footprints.csv", ["日期","員工","類型","定位/數值","狀態","備註"], [[r.recorded_on,r.employee.name if r.employee else "",r.record_type,r.value,r.status,r.notes] for r in rows])
            employees = report_query(Employee, filters).join(EmployeeProfile, EmployeeProfile.employee_id == Employee.id).order_by(Employee.code).all()
            return csv_response(f"{job.year_month}-employee-locations.csv", ["員工編號","姓名","狀態","縣市","行政區","緯度","經度"], [[e.code,e.name,e.status,e.profile.city if e.profile else "",e.profile.district if e.profile else "",e.profile.latitude if e.profile else "",e.profile.longitude if e.profile else ""] for e in employees])
        if job.report_type == "表單評估總表" or job.report_type.startswith("居服員紀錄表單"):
            query = FormRecord.query.join(Client).filter(FormRecord.filled_on >= month_start, FormRecord.filled_on < month_end)
            if filters.get("supervisor"):
                query = query.filter(Client.main_supervisor == filters["supervisor"])
            rows = query.order_by(FormRecord.filled_on, FormRecord.id).all()
            return csv_response(f"{job.year_month}-forms.csv", ["填表日期","案號","個案","督導","表單","下次評估","填寫人","狀態","內容"], [[r.filled_on,r.client.case_no,r.client.name,r.client.main_supervisor,r.form_type,r.next_review_on or "",r.filled_by,r.status,r.content] for r in rows])
        if job.report_type in {"差勤與請假", "員工出勤表", "員工出勤(假別)統計表", "請假紀錄總表"}:
            attendance = report_query(Attendance, filters).filter(Attendance.work_date >= month_start, Attendance.work_date < month_end).order_by(Attendance.work_date, Attendance.id).all()
            leaves = report_query(LeaveRecord, filters).filter(LeaveRecord.start_date < month_end, LeaveRecord.end_date >= month_start).order_by(LeaveRecord.start_date, LeaveRecord.id).all()
            rows = [["差勤",r.work_date,r.employee.code,r.employee.name,r.clock_in or "",r.clock_out or "",r.has_leave,r.notes] for r in attendance]
            rows.extend([["請假",r.start_date,r.employee.code,r.employee.name,r.leave_type,r.end_date,r.status,r.notes] for r in leaves])
            return csv_response(f"{job.year_month}-attendance-leave.csv", ["資料類型","日期/起日","員工編號","姓名","上班/假別","下班/迄日","狀態/請假","備註"], rows)
        if job.report_type == "合約到期清單":
            rows = report_query(Contract, filters).join(Client).filter(db.or_(Contract.end_date.is_(None), Contract.end_date >= month_start, Contract.end_date < month_end)).order_by(Contract.end_date, Contract.id).all()
            return csv_response(f"{job.year_month}-contracts.csv", ["合約編號","案號","個案","起始日","到期日","狀態","備註"], [[r.contract_no,r.client.case_no,r.client.name,r.start_date,r.end_date or "",r.status,r.notes] for r in rows])
        if job.report_type == "個案狀態異動":
            rows = (ClientStatusHistory.query.join(Client).filter(ClientStatusHistory.created_at >= datetime.combine(month_start, datetime.min.time()), ClientStatusHistory.created_at < datetime.combine(month_end, datetime.min.time())).order_by(ClientStatusHistory.created_at, ClientStatusHistory.id).all())
            return csv_response(f"{job.year_month}-client-status-history.csv", ["異動時間","案號","個案","狀態","開始日","結束日","原因","備註"], [[r.created_at,r.client.case_no,r.client.name,r.status,r.start_date,r.end_date or "",r.reason,r.notes] for r in rows])
        if job.report_type == "個人化服務時間":
            rows = (report_query(PersonalizedServiceTime, filters).join(Client).join(ServiceItem).order_by(Client.case_no, ServiceItem.code).all())
            return csv_response(f"{job.year_month}-personalized-service-time.csv", ["案號","個案","服務項目","分鐘","綁定服務時間","備註"], [[r.client.case_no,r.client.name,r.service_item.code,r.minutes,"是" if r.bind_service_time else "否",r.notes] for r in rows])
        service_summary_types = {"服務紀錄總表", "中央服務紀錄", "中央服務紀錄(區間)", "C碼服務紀錄", "服務紀錄與費用明細", "長照服務統計(聯護系統)", "長照服務統計(聯護系統)(區間)", "服務時數統計表", "機構效益表", "個案月報表", "個案服務需求統計表", "居服員服務項目統計表", "居家服務員服務總時數統計表", "居服員績效表", "督導績效報表", "身心障礙者居家照顧服務成果", "支援報備名冊", "每年喘息短照計畫報表"}
        if job.report_type in service_summary_types:
            query = report_query(ServiceRecord, filters).join(Client).join(Employee).join(ServiceItem).filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end)
            if filters.get("service_start"):
                query = query.filter(ServiceRecord.service_date >= parse_date(filters["service_start"]))
            if filters.get("service_end"):
                query = query.filter(ServiceRecord.service_date <= parse_date(filters["service_end"]))
            if filters.get("supervisor"):
                query = query.filter(Client.main_supervisor == filters["supervisor"])
            rows = query.order_by(ServiceRecord.service_date, ServiceRecord.id).all()
            if job.report_type in {"服務時數統計表", "機構效益表", "居服員服務項目統計表", "居家服務員服務總時數統計表", "居服員績效表", "督導績效報表"}:
                grouped = {}
                for record in rows:
                    key = record.employee.name if job.report_type != "督導績效報表" else record.client.main_supervisor
                    item = grouped.setdefault(key, [key, 0, 0, 0])
                    item[1] += 1; item[2] += record.minutes or 0; item[3] += (record.quantity or 0) * (record.service_item.price or 0)
                return csv_response(f"{job.year_month}-service-summary.csv", ["對象","服務筆數","服務分鐘","服務金額"], list(grouped.values()))
            return csv_response(f"{job.year_month}-services.csv", ["日期","案號","個案","督導","員工","項目","數量","分鐘","單價","小計","狀態"], [[r.service_date,r.client.case_no,r.client.name,r.client.main_supervisor,r.employee.name,r.service_item.code,r.quantity,r.minutes,r.service_item.price,(r.quantity or 0) * (r.service_item.price or 0),r.status] for r in rows])
        if job.report_type in {"個案收費單", "個案收據", "個案收據簡版(收據報表)", "個案收據(區間)", "個案收據(高雄客製化)"}:
            query = report_query(ServiceRecord, filters).join(Client).join(ServiceItem).filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end)
            if filters.get("supervisor"):
                query = query.filter(Client.main_supervisor == filters["supervisor"])
            rows = query.order_by(Client.case_no, ServiceRecord.service_date).all()
            return csv_response(f"{job.year_month}-client-fees.csv", ["案號","個案","督導","日期","服務項目","數量","分鐘","單價","小計","狀態"], [[r.client.case_no,r.client.name,r.client.main_supervisor,r.service_date,r.service_item.code,r.quantity,r.minutes,r.service_item.price,(r.quantity or 0) * (r.service_item.price or 0),r.status] for r in rows])
        if job.report_type in {"附約單", "合約到期清單"}:
            rows = report_query(Contract, filters).join(Client).filter(db.or_(Contract.end_date.is_(None), Contract.end_date >= month_start, Contract.end_date < month_end)).order_by(Contract.end_date, Contract.id).all()
            return csv_response(f"{job.year_month}-contracts.csv", ["合約編號","案號","個案","起始日","到期日","狀態","備註"], [[r.contract_no,r.client.case_no,r.client.name,r.start_date,r.end_date or "",r.status,r.notes] for r in rows])
        if job.report_type in {"人力成本分析表", "時薪制居服員特休時數表", "原民離島及偏遠地區照服員獎勵津貼清冊"}:
            rows = report_query(ServiceRecord, filters).filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end).all()
            output = []
            for employee in report_query(Employee, filters).order_by(Employee.code).all():
                own = [r for r in rows if r.employee_id == employee.id]
                minutes = sum(r.minutes or 0 for r in own)
                output.append([employee.code, employee.name, employee.salary_type, round(minutes / 60, 2), employee.hourly_rate, employee.monthly_salary])
            return csv_response(f"{job.year_month}-labor-cost.csv", ["員工編號","姓名","薪資類型","服務時數","時薪","月薪"], output)
        if job.report_type in {"積分查詢年度總表", "積分查詢人員課程細項表"}:
            rows = report_query(Certificate, filters).join(Employee).order_by(Employee.code, Certificate.expires_on).all()
            return csv_response(f"{job.year_month}-employee-training.csv", ["員工編號","姓名","證書/課程","證書編號","發證日","到期日","備註"], [[r.employee.code,r.employee.name,r.cert_type,r.cert_no,r.issued_on or "",r.expires_on or "",r.notes] for r in rows])
        if "員工" in job.report_type and job.report_type not in {"員工出勤表", "員工出勤(假別)統計表", "員工班表", "員工體溫統計表"}:
            rows = report_query(Employee, filters).order_by(Employee.code).all()
            return csv_response(f"{job.year_month}-employees.csv", ["員工編號","姓名","角色","狀態","電話","薪制","時薪","月薪"], [[e.code,e.name,e.role,e.status,e.phone,e.salary_type,e.hourly_rate,e.monthly_salary] for e in rows])
        if "薪資" in job.report_type or "拆帳" in job.report_type:
            records = report_query(ServiceRecord, filters).filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end).all()
            rules = PayrollSetting.query.filter_by(active=True).all()
            allowance = sum(row.amount for row in rules if row.setting_type == "加給")
            deduction = sum(row.amount for row in rules if row.setting_type == "預扣")
            output_rows = []
            for employee in report_query(Employee, filters).order_by(Employee.code).all():
                own = [record for record in records if record.employee_id == employee.id]
                minutes = sum(record.minutes for record in own)
                service_amount = sum(record.quantity * record.service_item.price for record in own)
                base = employee.monthly_salary if employee.salary_type == "月薪制" else round(minutes / 60 * employee.hourly_rate)
                output_rows.append([employee.code, employee.name, employee.salary_type, round(minutes / 60, 2), base, allowance, deduction, base + allowance - deduction, service_amount])
            return csv_response(f"{job.year_month}-payroll.csv", ["員工編號","姓名","薪資類型","服務時數","本薪／時薪小計","加給","預扣","應發薪資","服務收入"], output_rows)
        if job.report_type.startswith("機構表單-"):
            form_type = job.report_type.removeprefix("機構表單-")
            query = FormRecord.query.join(Client).filter(FormRecord.form_type == form_type, FormRecord.filled_on >= month_start, FormRecord.filled_on < month_end)
            if filters.get("supervisor"):
                query = query.filter(Client.main_supervisor == filters["supervisor"])
            rows = query.order_by(FormRecord.filled_on, Client.case_no).all()
            return csv_response(f"{job.year_month}-evaluation.csv", ["案號","個案","督導","表單","填表日期","下次評估","填寫人","狀態","內容"], [[row.client.case_no,row.client.name,row.client.main_supervisor,row.form_type,row.filled_on,row.next_review_on or "",row.filled_by,row.status,row.content] for row in rows])
        if "服務" in job.report_type or "核銷" in job.report_type:
            query = report_query(ServiceRecord, filters).join(Client).filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end)
            if filters.get("service_start"):
                query = query.filter(ServiceRecord.service_date >= parse_date(filters["service_start"]))
            if filters.get("service_end"):
                query = query.filter(ServiceRecord.service_date <= parse_date(filters["service_end"]))
            if filters.get("supervisor"):
                query = query.filter(Client.main_supervisor == filters["supervisor"])
            rows = query.order_by(ServiceRecord.service_date, ServiceRecord.id).all()
            return csv_response(f"{job.year_month}-services.csv", ["日期","案號","個案","督導","員工","項目","數量","分鐘","單價","小計","狀態"], [[r.service_date,r.client.case_no,r.client.name,r.client.main_supervisor,r.employee.name,r.service_item.code,r.quantity,r.minutes,r.service_item.price,r.quantity * r.service_item.price,r.status] for r in rows])
        query = report_query(Client, filters)
        statuses = [{"暫停服務": "暫停"}.get(value, value) for value in filters.get("status", [])]
        if statuses:
            query = query.filter(Client.status.in_(statuses))
        if filters.get("supervisor"):
            query = query.filter(Client.main_supervisor == filters["supervisor"])
        if filters.get("service_start"):
            query = query.filter(Client.service_start >= parse_date(filters["service_start"]))
        if filters.get("service_end"):
            query = query.filter(Client.service_start <= parse_date(filters["service_end"]))
        if filters.get("records_only"):
            client_ids = db.session.query(ServiceRecord.client_id).filter(ServiceRecord.service_date >= month_start, ServiceRecord.service_date < month_end)
            query = query.filter(Client.id.in_(client_ids))
        rows = query.order_by(Client.case_no).all()
        return csv_response(f"{job.year_month}-clients.csv", ["案號","姓名","狀態","CMS","督導","電話","地址"], [[c.case_no,c.name,c.status,c.cms_level,c.main_supervisor,c.phone,c.address] for c in rows])

    @app.route("/reports/jobs/<int:item_id>.zip")
    @login_required
    def report_job_download_zip(item_id: int):
        job = db.get_or_404(ReportJob, item_id)
        filters = job_filters(job)
        if job.report_type in REPORTS:
            builder = REPORTS[job.report_type][0]
            kwargs = {}
            if builder == split_service_xlsx_bytes:
                kwargs["a_code_equal"] = job.report_type.endswith("(A碼均分)")
            if builder == receipt_zip_bytes:
                kwargs["simplified"] = job.report_type.startswith("個案收據簡版")
            content = builder(job, filters, *report_period(job, filters), **kwargs)
            return send_file(io.BytesIO(content), as_attachment=True, download_name=report_filename(job, filters))
        csv_result = report_job_download(item_id)
        if not isinstance(csv_result, Response):
            return csv_result
        csv_name = f"report-{item_id}.csv"
        disposition = csv_result.headers.get("Content-Disposition", "")
        match = re.search(r'filename="([^"]+)"', disposition)
        if match:
            csv_name = match.group(1)
        report_stem = f"{job.year_month.replace('-', '年')}月_{job.report_type}"
        workbook_name = f"{report_stem}.xlsx"
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
            bundle.writestr(workbook_name, xlsx_bytes_from_csv(csv_result.get_data()))
        archive.seek(0)
        return Response(archive.getvalue(), mimetype="application/zip", headers={
            "Content-Disposition": f'attachment; filename="{report_stem}.zip"',
        })

    @app.route("/reports/<kind>.csv")
    @login_required
    def report_csv(kind: str):
        if kind == "clients":
            return csv_response("clients.csv", ["案號","姓名","狀態","CMS","電話","地址"], [[c.case_no,c.name,c.status,c.cms_level,c.phone,c.address] for c in Client.query.all()])
        if kind == "employees":
            return csv_response("employees.csv", ["員工編號","姓名","角色","狀態","電話","時薪"], [[e.code,e.name,e.role,e.status,e.phone,e.hourly_rate] for e in Employee.query.all()])
        if kind == "records":
            return csv_response("records.csv", ["日期","個案","員工","項目","分鐘","狀態"], [[r.service_date,r.client.name,r.employee.name,r.service_item.code,r.minutes,r.status] for r in ServiceRecord.query.all()])
        if kind == "schedules":
            return csv_response("schedules.csv", ["日期","開始","結束","案號","個案","員工","服務項目","數量","狀態"], [[r.service_date,r.start_time,r.end_time,r.client.case_no,r.client.name,r.employee.name,r.service_item.code,r.quantity,r.status] for r in Schedule.query.order_by(Schedule.service_date, Schedule.start_time).all()])
        if kind == "visits":
            return csv_response("visits.csv", ["訪視日期","案號","個案","訪視人員","類型","地點","核閱"], [[r.visit_on,r.client.case_no,r.client.name,r.employee.name if r.employee else r.reviewer,r.visit_type,r.location,"是" if r.reviewed else "否"] for r in VisitRecord.query.order_by(VisitRecord.visit_on).all()])
        if kind == "health":
            return csv_response("health.csv", ["日期","類型","案號","個案","員工","廠牌","數值/劑次","狀態","備註"], [[r.recorded_on,r.record_type,r.client.case_no if r.client else "",r.client.name if r.client else "",r.employee.name if r.employee else "",r.brand,r.value,r.status,r.notes] for r in HealthRecord.query.order_by(HealthRecord.recorded_on).all()])
        abort(404)

    @app.route("/settings", methods=["GET", "POST"])
    @login_required
    @admin_required
    def settings():
        inst = Institution.query.first() or Institution()
        if request.method == "POST":
            section = request.form.get("section", "basic")
            if section == "basic":
                inst.name = request.form["name"].strip()
                inst.tax_id = request.form.get("tax_id", "")
                inst.phone = request.form.get("phone", "")
                inst.address = request.form.get("address", "")
                inst.idle_minutes = safe_int(request.form.get("idle_minutes"), 60)
                inst.transfer_minutes = safe_int(request.form.get("transfer_minutes"), 30)
                db.session.add(inst)
                for key in ["short_name","fax","license_no","city","capacity","employee_categories","client_categories","client_sources","bank_name","bank_account","bank_branch","bank_owner"]:
                    save_setting("basic_extra", key, request.form.get(key, ""))
                for key in ["b_minutes","g_minutes","s_minutes","c_minutes","no_show_fee","split_mode","time_source","export_format"]:
                    save_setting("service", key, request.form.get(key, ""))
            else:
                for key, value in request.form.items():
                    if key != "section":
                        save_setting(section, key, value)
                for key in request.form.getlist("checkbox_keys"):
                    save_setting(section, key, "on" if request.form.get(key) == "on" else "off")
            log_action("機構設定", "儲存", section)
            db.session.commit()
            flash("機構設定已儲存。", "success")
            return redirect(url_for("settings", section=section))
        values = {(r.section, r.key): r.value for r in AppSetting.query.all()}
        return render_template("settings.html", inst=inst, values=values, roles=["管理員","主任","督導員","居服員","行政人員","護理師"], selected_section=request.args.get("section", "basic"))

    @app.route("/audit-logs")
    @login_required
    def audit_logs():
        return render_template("audit_logs.html", logs=AuditLog.query.order_by(AuditLog.created_at.desc()).limit(200).all())

    @app.route("/calendar", defaults={"section": "institution"}, methods=["GET", "POST"])
    @app.route("/calendar/<section>", methods=["GET", "POST"])
    @login_required
    def calendar_events(section: str):
        if section not in {"institution", "personal"}: abort(404)
        if request.method == "POST":
            if request.form.get("action") == "quick_weekends":
                if section != "institution":
                    abort(400)
                year = safe_int(request.form.get("year"), date.today().year)
                existing = {value for value, in db.session.query(CalendarEvent.event_date).filter(CalendarEvent.event_date >= date(year, 1, 1), CalendarEvent.event_date < date(year + 1, 1, 1)).all()}
                for month in range(1, 13):
                    for week in Calendar(firstweekday=6).monthdatescalendar(year, month):
                        for day in week:
                            if day.year == year and day.month == month and day.weekday() >= 5 and day not in existing:
                                db.session.add(CalendarEvent(title="例休假", event_date=day, event_type="機構行事曆", owner="全部"))
                                existing.add(day)
                log_action("行事曆", "快速設定例休假", str(year))
                db.session.commit()
                flash("例休假已設定。", "success")
                return redirect(url_for("calendar_events", section=section, year=year))
            item_id = safe_int(request.form.get("item_id"))
            row = (db.session.get(CalendarEvent, item_id) or abort(404)) if item_id else CalendarEvent()
            if item_id and row.event_type != ("個人行事曆" if section == "personal" else "機構行事曆"):
                abort(404)
            row.title = request.form["title"].strip()
            row.event_date = parse_date(request.form.get("event_date"), date.today())
            row.event_type = "個人行事曆" if section == "personal" else request.form.get("event_type", "機構行事曆")
            row.owner = request.form.get("owner", "").strip() if section == "personal" else request.form.get("owner", "全部")
            if section == "personal" and not row.owner:
                raise ValueError("個人行事曆必須選擇員工。")
            row.notes = request.form.get("notes", "")
            db.session.add(row)
            log_action("行事曆", "編輯" if item_id else "新增", row.title)
            db.session.commit()
            flash("行事曆事件已儲存。", "success")
            return redirect(url_for("calendar_events", section=section, year=row.event_date.year))
        year = min(max(safe_int(request.args.get("year"), date.today().year), 2000), 2100)
        owner = request.args.get("owner", "")
        show_institution = request.args.get("show_institution", "on") == "on"
        query = CalendarEvent.query.filter(CalendarEvent.event_date >= date(year, 1, 1), CalendarEvent.event_date < date(year + 1, 1, 1))
        if section == "institution": query = query.filter(CalendarEvent.event_type == "機構行事曆")
        else:
            personal_filter = db.and_(CalendarEvent.event_type == "個人行事曆", CalendarEvent.owner == owner) if owner else CalendarEvent.event_type == "個人行事曆"
            query = query.filter(db.or_(personal_filter, CalendarEvent.event_type == "機構行事曆") if show_institution else personal_filter)
        events = query.order_by(CalendarEvent.event_date).all()
        events_by_date = {}
        for event in events: events_by_date.setdefault(event.event_date, []).append(event)
        months = [{"number": month, "name": f"{month}月", "weeks": Calendar(firstweekday=6).monthdatescalendar(year, month)} for month in range(1, 13)]
        edit_row = db.session.get(CalendarEvent, safe_int(request.args.get("edit"))) if request.args.get("edit") else None
        if edit_row and (edit_row.event_type != ("個人行事曆" if section == "personal" else "機構行事曆") or (section == "personal" and owner and edit_row.owner != owner)):
            abort(404)
        return render_template("calendar.html", section=section, year=year, months=months, events_by_date=events_by_date,
                               employees=Employee.query.order_by(Employee.name).all(), owner=owner, show_institution=show_institution,
                               edit_row=edit_row, today=date.today())

    @app.route("/calendar.csv")
    @login_required
    def calendar_csv():
        year = min(max(safe_int(request.args.get("year"), date.today().year), 2000), 2100)
        section = request.args.get("section", "institution")
        query = CalendarEvent.query.filter(CalendarEvent.event_date >= date(year, 1, 1), CalendarEvent.event_date < date(year + 1, 1, 1))
        query = query.filter(CalendarEvent.event_type == ("個人行事曆" if section == "personal" else "機構行事曆"))
        if section == "personal" and request.args.get("owner"):
            query = query.filter(CalendarEvent.owner == request.args.get("owner"))
        rows = query.order_by(CalendarEvent.event_date).all()
        return csv_response("calendar.csv", ["日期","標題","類型","對象","備註"], [[r.event_date,r.title,r.event_type,r.owner,r.notes] for r in rows])

    @app.route("/visit-records", methods=["GET", "POST"])
    @login_required
    def visit_records():
        if request.method == "POST":
            item_id = safe_int(request.form.get("item_id"))
            row = (db.session.get(VisitRecord, item_id) or abort(404)) if item_id else VisitRecord()
            row.client_id = safe_int(request.form.get("client_id"))
            row.employee_id = safe_int(request.form.get("employee_id")) or None
            db.get_or_404(Client, row.client_id)
            if row.employee_id:
                db.get_or_404(Employee, row.employee_id)
            row.filled_on = parse_date(request.form.get("filled_on"), date.today())
            row.next_review_on = parse_date(request.form.get("next_review_on"))
            row.visit_on = parse_date(request.form.get("visit_on"), date.today())
            row.visit_type = request.form.get("visit_type", "家訪")
            row.location = request.form.get("location", "案家")
            row.subject = request.form.get("subject", "個案及家屬")
            row.content = request.form.get("content", "")
            row.follow_up = request.form.get("follow_up", "")
            row.reviewer = request.form.get("reviewer", "").strip() or current_user.name
            db.session.add(row)
            log_action("督導訪視", "編輯" if item_id else "新增", str(row.client_id))
            db.session.commit()
            flash("督導訪視紀錄已儲存。", "success")
            return redirect(url_for("visit_records"))
        query = VisitRecord.query.join(Client).outerjoin(Employee)
        if request.args.get("reviewer"):
            query = query.filter(VisitRecord.reviewer.contains(request.args.get("reviewer")))
        if request.args.get("client_id"):
            query = query.filter(VisitRecord.client_id == safe_int(request.args.get("client_id")))
        review_status = request.args.get("review_status", "unreviewed")
        if review_status != "all":
            query = query.filter(VisitRecord.reviewed == (review_status == "reviewed"))
        date_type = request.args.get("date_type", "filled_on")
        date_column = {"filled_on": VisitRecord.filled_on, "visit_on": VisitRecord.visit_on, "next_review_on": VisitRecord.next_review_on}.get(date_type, VisitRecord.filled_on)
        period_type = request.args.get("period_type", "month")
        if period_type not in {"month", "date"}:
            period_type = "month"
        current_month = date.today().strftime("%Y-%m")
        if period_type == "month":
            start_value = request.args.get("start_month", current_month)
            end_value = request.args.get("end_month", current_month)
            start_date = parse_date(f"{start_value}-01")
            end_month_date = parse_date(f"{end_value}-01")
            end_date = (date(end_month_date.year, end_month_date.month, monthrange(end_month_date.year, end_month_date.month)[1])
                        if end_month_date else None)
        else:
            start_value = request.args.get("start", date.today().replace(day=1).isoformat())
            end_value = request.args.get("end", date.today().isoformat())
            start_date, end_date = parse_date(start_value), parse_date(end_value)
        if start_date:
            query = query.filter(date_column >= start_date)
        if end_date:
            query = query.filter(date_column <= end_date)
        column_filters = {
            "next_fill_date": (VisitRecord.next_review_on, False),
            "client_name": (Client.name, True),
            "visit_date": (VisitRecord.visit_on, False),
            "visit_reviewer": (VisitRecord.reviewer, True),
            "servicer": (Employee.name, True),
            "place": (VisitRecord.location, True),
            "method": (VisitRecord.visit_type, True),
            "subject": (VisitRecord.subject, True),
            "content": (VisitRecord.content, True),
            "trace": (VisitRecord.follow_up, True),
        }
        for argument, (column, partial) in column_filters.items():
            value = request.args.get(argument, "").strip()
            if value:
                query = query.filter(column.contains(value) if partial else column == parse_date(value))
        ordered_query = query.order_by(VisitRecord.filled_on.desc(), VisitRecord.id.desc())
        filtered_ids = [item_id for (item_id,) in ordered_query.with_entities(VisitRecord.id).all()]
        per_page = safe_int(request.args.get("per_page"), 5)
        per_page = per_page if per_page in {5, 10, 20, 50} else 5
        page = max(safe_int(request.args.get("page"), 1), 1)
        pagination = ordered_query.paginate(page=page, per_page=per_page, error_out=False)
        rows = pagination.items
        review_metadata = {}
        for row in rows:
            saved_review = setting_value("visit-review", str(row.id), "")
            if saved_review:
                review_date, _, reviewed_by = saved_review.partition("|")
                review_metadata[row.id] = {"date": review_date, "by": reviewed_by}
        page_args = request.args.to_dict()
        prev_url = url_for("visit_records", **{**page_args, "page": pagination.prev_num}) if pagination.has_prev else ""
        next_url = url_for("visit_records", **{**page_args, "page": pagination.next_num}) if pagination.has_next else ""
        edit_row = db.session.get(VisitRecord, safe_int(request.args.get("edit"))) if request.args.get("edit") else None
        reviewers = [name for (name,) in db.session.query(VisitRecord.reviewer).filter(VisitRecord.reviewer != "").distinct().order_by(VisitRecord.reviewer).all()]
        return render_template("visit_records_parity.html", rows=rows, edit_row=edit_row, today=date.today(),
                               clients=Client.query.order_by(Client.id).all(),
                               employees=Employee.query.order_by(Employee.id).all(), review_status=review_status,
                               date_type=date_type, period_type=period_type, start_value=start_value,
                               end_value=end_value, filtered_ids=filtered_ids, pagination=pagination,
                               per_page=per_page, prev_url=prev_url, next_url=next_url, reviewers=reviewers,
                               review_metadata=review_metadata)

    @app.post("/visit-records/bulk-review")
    @login_required
    def visit_bulk_review():
        reviewed = request.form.get("reviewed", "1") == "1"
        ids = [safe_int(x) for x in request.form.getlist("selected") if safe_int(x)]
        if not ids:
            flash("請先選擇要核閱的訪視紀錄。", "error")
            return redirect(url_for("visit_records"))
        rows = VisitRecord.query.filter(VisitRecord.id.in_(ids)).all()
        for row in rows:
            row.reviewed = reviewed
            save_setting("visit-review", str(row.id), f"{date.today().isoformat()}|{current_user.name}" if reviewed else "")
        count = len(rows)
        log_action("督導訪視", "一鍵核閱" if reviewed else "取消核閱", str(count))
        db.session.commit()
        flash(f"已更新 {count} 筆訪視紀錄。", "success")
        return redirect(url_for("visit_records"))

    @app.post("/visit-records/<int:item_id>/copy")
    @login_required
    def visit_copy(item_id: int):
        src = db.get_or_404(VisitRecord, item_id)
        row = VisitRecord(client_id=src.client_id, employee_id=src.employee_id, filled_on=date.today(), next_review_on=src.next_review_on, visit_on=date.today(), visit_type=src.visit_type, location=src.location, subject=src.subject, content=src.content, follow_up=src.follow_up, reviewer=current_user.name)
        db.session.add(row)
        log_action("督導訪視", "複製", str(item_id))
        db.session.commit()
        flash("訪視紀錄已複製。", "success")
        return redirect(url_for("visit_records"))

    @app.route("/visit-records.csv")
    @login_required
    def visit_records_csv():
        query = VisitRecord.query.join(Client).outerjoin(Employee)
        if request.args.get("reviewer"):
            query = query.filter(VisitRecord.reviewer.contains(request.args.get("reviewer")))
        if request.args.get("client_id"):
            query = query.filter(VisitRecord.client_id == safe_int(request.args.get("client_id")))
        if request.args.get("review_status") in {"reviewed", "unreviewed"}:
            query = query.filter(VisitRecord.reviewed == (request.args.get("review_status") == "reviewed"))
        date_column = {"filled_on": VisitRecord.filled_on, "visit_on": VisitRecord.visit_on, "next_review_on": VisitRecord.next_review_on}.get(request.args.get("date_type"), VisitRecord.filled_on)
        if request.args.get("period_type", "month") == "month":
            start_month = parse_date(f"{request.args.get('start_month', date.today().strftime('%Y-%m'))}-01")
            end_month = parse_date(f"{request.args.get('end_month', date.today().strftime('%Y-%m'))}-01")
            if start_month:
                query = query.filter(date_column >= start_month)
            if end_month:
                query = query.filter(date_column <= date(end_month.year, end_month.month, monthrange(end_month.year, end_month.month)[1]))
        else:
            if request.args.get("start"):
                query = query.filter(date_column >= parse_date(request.args.get("start")))
            if request.args.get("end"):
                query = query.filter(date_column <= parse_date(request.args.get("end")))
        for argument, (column, partial) in {
            "next_fill_date": (VisitRecord.next_review_on, False), "client_name": (Client.name, True),
            "visit_date": (VisitRecord.visit_on, False), "visit_reviewer": (VisitRecord.reviewer, True),
            "servicer": (Employee.name, True), "place": (VisitRecord.location, True),
            "method": (VisitRecord.visit_type, True), "subject": (VisitRecord.subject, True),
            "content": (VisitRecord.content, True), "trace": (VisitRecord.follow_up, True),
        }.items():
            value = request.args.get(argument, "").strip()
            if value:
                query = query.filter(column.contains(value) if partial else column == parse_date(value))
        rows = query.order_by(VisitRecord.filled_on.desc()).all()
        return csv_response("visit-records.csv", ["填表日期","下次評估","個案","訪視日期","訪視","服務員","地點","方式","對象","內容","追蹤","核閱日期","核閱人"], [[r.filled_on,r.next_review_on or "",r.client.name,r.visit_on,r.reviewer,r.employee.name if r.employee else "",r.location,r.visit_type,r.subject,r.content,r.follow_up,(setting_value("visit-review", str(r.id), "").partition("|")[0] if r.reviewed else ""),(setting_value("visit-review", str(r.id), "").partition("|")[2] if r.reviewed else "")] for r in rows])

    @app.route("/forms", methods=["GET", "POST"])
    @login_required
    def form_overview():
        if request.method == "POST":
            item_id = safe_int(request.form.get("item_id"))
            row = (db.session.get(FormRecord, item_id) or abort(404)) if item_id else FormRecord()
            row.client_id = safe_int(request.form.get("client_id"))
            db.get_or_404(Client, row.client_id)
            row.form_type = request.form.get("form_type", "定期評估表單")
            row.filled_on = parse_date(request.form.get("filled_on"), date.today())
            row.next_review_on = parse_date(request.form.get("next_review_on"))
            row.filled_by = request.form.get("filled_by", "").strip() or current_user.name
            row.status = request.form.get("status", "已完成")
            row.content = request.form.get("content", "")
            db.session.add(row)
            log_action("表單總覽", "編輯" if item_id else "新增", row.form_type)
            db.session.commit()
            flash("表單已儲存。", "success")
            return redirect(url_for("form_overview"))
        form_types = ["1-01 (ADLs)個案日常活動功能量表","1-02 (IADLs)工具性日常生活活動量表","個案追蹤紀錄表","督導訪視紀錄表","需求評估紀錄表","服務異動申請單"]
        query = FormRecord.query.join(Client)
        if request.args.get("form_type"):
            query = query.filter(FormRecord.form_type == request.args.get("form_type"))
        if request.args.get("case_no"):
            query = query.filter(Client.case_no.contains(request.args.get("case_no")))
        if request.args.get("name"):
            query = query.filter(Client.name.contains(request.args.get("name")))
        if request.args.get("client_status"):
            query = query.filter(Client.status == request.args.get("client_status"))
        period_type = request.args.get("period_type", "month")
        if period_type == "month":
            start_month = request.args.get("start_month", date.today().strftime("%Y-%m"))
            end_month = request.args.get("end_month", date.today().strftime("%Y-%m"))
            start_value = f"{start_month}-01"
            end_month_date = parse_date(f"{end_month}-01")
            end_value = (date(end_month_date.year, end_month_date.month, monthrange(end_month_date.year, end_month_date.month)[1]).isoformat() if end_month_date else date.today().isoformat())
        else:
            start_value = request.args.get("start", date.today().replace(day=1).isoformat())
            end_value = request.args.get("end", date.today().isoformat())
        if parse_date(start_value): query = query.filter(FormRecord.filled_on >= parse_date(start_value))
        if parse_date(end_value): query = query.filter(FormRecord.filled_on <= parse_date(end_value))
        if request.args.get("filled_date"):
            query = query.filter(FormRecord.filled_on == parse_date(request.args.get("filled_date")))
        if request.args.get("next_review_date"):
            query = query.filter(FormRecord.next_review_on == parse_date(request.args.get("next_review_date")))
        if request.args.get("filled_by"):
            query = query.filter(FormRecord.filled_by.contains(request.args.get("filled_by")))
        rows = query.order_by(FormRecord.filled_on.desc(), FormRecord.id.desc()).all()
        edit_row = db.session.get(FormRecord, safe_int(request.args.get("edit"))) if request.args.get("edit") else None
        return render_template("forms_overview.html", rows=rows, edit_row=edit_row, form_types=form_types,
                               clients=Client.query.order_by(Client.id).all(), today=date.today(), start_value=start_value, end_value=end_value, period_type=period_type)

    @app.post("/forms/<int:item_id>/copy")
    @login_required
    def form_copy(item_id: int):
        src = db.get_or_404(FormRecord, item_id)
        db.session.add(FormRecord(client_id=src.client_id, form_type=src.form_type, filled_on=date.today(), next_review_on=src.next_review_on, filled_by=current_user.name, status="草稿", content=src.content))
        log_action("表單總覽", "複製", str(item_id))
        db.session.commit()
        flash("表單已複製為草稿。", "success")
        return redirect(url_for("form_overview"))

    @app.route("/forms.csv")
    @login_required
    def forms_csv():
        query = FormRecord.query.join(Client)
        if request.args.get("item_id"):
            query = query.filter(FormRecord.id == safe_int(request.args.get("item_id")))
        if request.args.get("form_type"):
            query = query.filter(FormRecord.form_type == request.args.get("form_type"))
        if request.args.get("case_no"):
            query = query.filter(Client.case_no.contains(request.args.get("case_no")))
        if request.args.get("name"):
            query = query.filter(Client.name.contains(request.args.get("name")))
        if request.args.get("client_status"):
            query = query.filter(Client.status == request.args.get("client_status"))
        if request.args.get("period_type") == "month":
            start_month = request.args.get("start_month")
            end_month = request.args.get("end_month")
            if start_month: query = query.filter(FormRecord.filled_on >= parse_date(f"{start_month}-01"))
            if end_month:
                end_date = parse_date(f"{end_month}-01")
                if end_date: query = query.filter(FormRecord.filled_on <= date(end_date.year, end_date.month, monthrange(end_date.year, end_date.month)[1]))
        else:
            if request.args.get("start"): query = query.filter(FormRecord.filled_on >= parse_date(request.args.get("start")))
            if request.args.get("end"): query = query.filter(FormRecord.filled_on <= parse_date(request.args.get("end")))
        if request.args.get("filled_date"): query = query.filter(FormRecord.filled_on == parse_date(request.args.get("filled_date")))
        if request.args.get("next_review_date"): query = query.filter(FormRecord.next_review_on == parse_date(request.args.get("next_review_date")))
        if request.args.get("filled_by"): query = query.filter(FormRecord.filled_by.contains(request.args.get("filled_by")))
        rows = query.order_by(FormRecord.filled_on.desc()).all()
        return csv_response("form-overview.csv", ["案號","姓名","狀態","表單類型","填表日期","下次評估","填寫人","內容"], [[r.client.case_no,r.client.name,r.status,r.form_type,r.filled_on,r.next_review_on or "",r.filled_by,r.content] for r in rows])

    @app.route("/form-reminders")
    @login_required
    def form_reminders():
        today = date.today()
        reminders = []
        for row in FormRecord.query.filter(FormRecord.next_review_on.isnot(None)).all():
            reminders.append({"client": row.client, "kind": row.form_type, "due": row.next_review_on, "source": "定期評估表單", "url": url_for("form_overview", edit=row.id)})
        for row in VisitRecord.query.filter(VisitRecord.next_review_on.isnot(None)).all():
            reminders.append({"client": row.client, "kind": row.visit_type, "due": row.next_review_on, "source": "督導訪視", "url": url_for("visit_records", edit=row.id, review_status="all")})
        for row in Contract.query.filter(Contract.end_date.isnot(None)).all():
            reminders.append({"client": row.client, "kind": f"合約 {row.contract_no}", "due": row.end_date, "source": "合約", "url": url_for("contracts", edit=row.id)})
        for row in CarePlan.query.filter(CarePlan.effective_to.isnot(None)).all():
            reminders.append({"client": row.client, "kind": "照顧計畫", "due": row.effective_to, "source": "照顧計畫", "url": url_for("client_detail", item_id=row.client_id, tab="care-plan")})
        for row in reminders:
            days = (row["due"] - today).days
            row["days"] = days
            row["status"] = "已逾期" if days < 0 else "今日到期" if days == 0 else "即將到期" if days <= 30 else "待辦"
        due_range = safe_int(request.args.get("due_days"), 7)
        exclude_days = safe_int(request.args.get("exclude_days"), 30)
        include_all_expired = request.args.get("include_all_expired") == "on"
        include_paused = request.args.get("include_paused") == "on"
        supervisor = request.args.get("supervisor", "")
        category = request.args.get("category", "")
        reminders = [row for row in reminders if (include_paused or row["client"].status == "服務中") and (not supervisor or supervisor in row["client"].main_supervisor) and (not category or (row["client"].profile and category in row["client"].profile.category))]
        reminders = [row for row in reminders if (row["due"] - today).days <= due_range and (include_all_expired or (row["due"] - today).days >= -exclude_days)]
        status = request.args.get("status", "")
        if status:
            reminders = [row for row in reminders if row["status"] == status]
        reminders.sort(key=lambda row: row["due"])
        grouped = {}
        for row in reminders: grouped.setdefault(row["client"].id, {"client": row["client"], "items": []})["items"].append(row)
        employee_reminders = []
        for row in Certificate.query.filter(Certificate.expires_on.isnot(None), Certificate.expires_on <= today + timedelta(days=due_range)).order_by(Certificate.expires_on).all():
            days = (row.expires_on - today).days
            if include_all_expired or days >= -exclude_days:
                employee_reminders.append({"employee": row.employee, "kind": row.cert_type, "due": row.expires_on,
                                           "status": "已逾期" if days < 0 else "今日到期" if days == 0 else "即將到期",
                                           "url": url_for("employee_detail", item_id=row.employee_id) + "#certificate"})
        supervisors = sorted({value for value, in db.session.query(Client.main_supervisor).filter(Client.main_supervisor != "").distinct().all() if value})
        categories = sorted({value for value, in db.session.query(ClientProfile.category).filter(ClientProfile.category != "").distinct().all() if value})
        return render_template("form_reminders.html", reminders=reminders, grouped=grouped.values(), status=status, today=today,
                               employee_reminders=employee_reminders, supervisors=supervisors, categories=categories,
                               due_range=due_range, exclude_days=exclude_days)

    @app.route("/contracts", methods=["GET", "POST"])
    @login_required
    def contracts():
        if request.method == "POST":
            item_id = safe_int(request.form.get("item_id"))
            row = (db.session.get(Contract, item_id) or abort(404)) if item_id else Contract()
            row.client_id = safe_int(request.form.get("client_id"))
            db.get_or_404(Client, row.client_id)
            row.contract_no = request.form.get("contract_no", "").strip()
            row.start_date = parse_date(request.form.get("start_date"), date.today())
            row.end_date = parse_date(request.form.get("end_date"))
            row.status = request.form.get("status", "有效")
            row.notes = request.form.get("notes", "")
            if row.end_date and row.end_date < row.start_date:
                flash("合約結束日不可早於開始日。", "error")
                return redirect(request.url)
            db.session.add(row)
            db.session.flush()
            upload = request.files.get("attachment")
            if upload and upload.filename:
                attachment_data = upload.read(10 * 1024 * 1024 + 1)
                if len(attachment_data) > 10 * 1024 * 1024:
                    raise ValueError("合約附件不可超過 10 MB。")
                allowed_types = {"application/pdf", "image/jpeg", "image/png", "image/webp"}
                if upload.mimetype not in allowed_types:
                    raise ValueError("合約附件僅支援 PDF、JPG、PNG 或 WebP。")
                db.session.add(EntityDocument(entity_type="contract", entity_id=row.id, kind="attachment",
                                              title=f"合約 {row.contract_no}", recorded_on=date.today(), status="完成",
                                              attachment_name=upload.filename, attachment_type=upload.mimetype,
                                              attachment_data=attachment_data, created_by=current_user.name))
            log_action("合約", "編輯" if item_id else "新增", row.contract_no)
            db.session.commit()
            flash("合約已儲存。", "success")
            return redirect(url_for("contracts"))
        query = Client.query.outerjoin(ClientProfile)
        if request.args.get("name"): query = query.filter(Client.name.contains(request.args.get("name")))
        if request.args.get("principal"): query = query.filter(ClientProfile.contact_name.contains(request.args.get("principal")))
        if request.args.get("status"): query = query.filter(Client.status == request.args.get("status"))
        contract_query = Contract.query
        contract_ids = db.session.query(Contract.client_id)
        has_contract_date_filter = False
        for arg_name, column, operator in [
            ("start_from", Contract.start_date, "ge"), ("start_to", Contract.start_date, "le"),
            ("end_from", Contract.end_date, "ge"), ("end_to", Contract.end_date, "le"),
        ]:
            filter_date = parse_date(request.args.get(arg_name))
            if filter_date:
                has_contract_date_filter = True
                contract_ids = contract_ids.filter(column >= filter_date if operator == "ge" else column <= filter_date)
                contract_query = contract_query.filter(column >= filter_date if operator == "ge" else column <= filter_date)
        if has_contract_date_filter:
            query = query.filter(Client.id.in_(contract_ids))
        clients = query.order_by(Client.id).all()
        contracts_by_client = {client.id: [] for client in clients}
        for contract in contract_query.filter(Contract.client_id.in_(contracts_by_client.keys())).order_by(Contract.start_date.desc()).all() if contracts_by_client else []:
            contracts_by_client[contract.client_id].append(contract)
        contract_ids_on_page = [contract.id for values in contracts_by_client.values() for contract in values]
        attachments = {}
        if contract_ids_on_page:
            for document in EntityDocument.query.filter(EntityDocument.entity_type == "contract", EntityDocument.entity_id.in_(contract_ids_on_page), EntityDocument.kind == "attachment").order_by(EntityDocument.created_at.desc()).all():
                attachments.setdefault(document.entity_id, document)
        clients_with_attachments = {contract.client_id for values in contracts_by_client.values() for contract in values if contract.id in attachments}
        edit_row = db.session.get(Contract, safe_int(request.args.get("edit"))) if request.args.get("edit") else None
        return render_template("contracts.html", clients=clients, contracts_by_client=contracts_by_client,
                               attachments=attachments, clients_with_attachments=clients_with_attachments,
                               edit_row=edit_row, today=date.today())

    @app.route("/attendance", defaults={"section": "records"}, methods=["GET", "POST"])
    @app.route("/attendance/<section>", methods=["GET", "POST"])
    @login_required
    def attendance(section: str):
        if section not in {"records", "leave", "settings", "shifts"}: abort(404)
        if request.method == "POST":
            item_id = safe_int(request.form.get("item_id"))
            if section == "records":
                row = (db.session.get(Attendance, item_id) or abort(404)) if item_id else Attendance()
                row.employee_id = safe_int(request.form.get("employee_id"))
                db.get_or_404(Employee, row.employee_id)
                row.work_date = parse_date(request.form.get("work_date"), date.today())
                row.clock_in = parse_time(request.form.get("clock_in")); row.clock_out = parse_time(request.form.get("clock_out"))
                row.overtime_start = parse_time(request.form.get("overtime_start")); row.overtime_end = parse_time(request.form.get("overtime_end"))
                require_time_order(row.clock_in, row.clock_out, "出勤")
                require_time_order(row.overtime_start, row.overtime_end, "加班")
                row.has_leave = request.form.get("has_leave") == "on"; row.notes = request.form.get("notes", "")
                db.session.add(row); target = str(row.employee_id)
            elif section == "leave":
                row = (db.session.get(LeaveRecord, item_id) or abort(404)) if item_id else LeaveRecord()
                row.employee_id = safe_int(request.form.get("employee_id")); row.leave_type = request.form.get("leave_type", "事假")
                db.get_or_404(Employee, row.employee_id)
                row.start_date = parse_date(request.form.get("start_date"), date.today()); row.end_date = parse_date(request.form.get("end_date"), row.start_date)
                row.status = {"同意休假": "已核准"}.get(request.form.get("status", "待審核"), request.form.get("status", "待審核")); row.notes = request.form.get("notes", "")
                if row.end_date < row.start_date:
                    flash("請假結束日不可早於開始日。", "error"); return redirect(request.url)
                db.session.add(row); db.session.flush()
                timing = row.timing or LeaveTiming(leave_id=row.id)
                timing.start_time = parse_time(request.form.get("start_time")); timing.end_time = parse_time(request.form.get("end_time"))
                if row.start_date == row.end_date:
                    require_time_order(timing.start_time, timing.end_time, "請假")
                db.session.add(timing); target = str(row.employee_id)
            elif section == "settings":
                work_days = safe_int(request.form.get("work_days"))
                work_hours = safe_float(request.form.get("work_hours"))
                late_minutes = safe_int(request.form.get("late_minutes"))
                if not 0 <= work_days <= 31:
                    raise ValueError("每月上班天數必須介於 0 到 31 天。")
                if work_hours is None or not 0 <= work_hours <= 24:
                    raise ValueError("每天上班時數必須介於 0 到 24 小時。")
                if late_minutes < 0:
                    raise ValueError("遲到寬限不可小於 0 分鐘。")
                clock_in = parse_time(request.form.get("clock_in"))
                clock_out = parse_time(request.form.get("clock_out"))
                lunch_start = parse_time(request.form.get("lunch_start"))
                lunch_end = parse_time(request.form.get("lunch_end"))
                if not clock_in or not clock_out or not lunch_start or not lunch_end:
                    raise ValueError("請填寫完整的上班、午休與下班時間。")
                require_time_order(clock_in, clock_out, "班別")
                require_time_order(lunch_start, lunch_end, "午休")
                if lunch_start < clock_in or lunch_end > clock_out:
                    raise ValueError("午休時間必須落在上班與下班時間之間。")
                for index in range(1, 11):
                    days = safe_int(request.form.get(f"leave_{index}"))
                    if days < 0:
                        raise ValueError("假別天數不可小於 0。")
                    save_setting("attendance", f"leave_{index}", str(days))
                    basis = request.form.get(f"leave_{index}_basis", "曆年制")
                    if basis not in {"曆年制", "週年制"}:
                        raise ValueError("假別計算方式不正確。")
                    save_setting("attendance", f"leave_{index}_basis", basis)
                    save_setting(
                        "attendance", f"leave_{index}_indivisible",
                        "1" if request.form.get(f"leave_{index}_indivisible") == "1" else "0",
                    )
                for key, value in request.form.items():
                    if key not in {"item_id"} and not key.startswith("leave_"):
                        save_setting("attendance", key, value)
                target = "差勤設定"
            else:
                employee_id = safe_int(request.form.get("employee_id")); year_month = request.form.get("year_month", date.today().strftime("%Y-%m"))
                db.get_or_404(Employee, employee_id)
                row = EmployeeShiftAssignment.query.filter_by(employee_id=employee_id, year_month=year_month).first() or EmployeeShiftAssignment(employee_id=employee_id, year_month=year_month)
                row.shift_name = request.form.get("shift_name", "早班"); db.session.add(row); target = str(employee_id)
            log_action("差勤", "編輯" if item_id else "新增", target)
            db.session.commit()
            flash("差勤資料已儲存。", "success")
            return redirect(url_for("attendance", section=section))
        if section == "leave":
            start_default = date(date.today().year, date.today().month, 1)
            end_default = date(date.today().year, date.today().month, monthrange(date.today().year, date.today().month)[1])
        else:
            start_default, end_default = date.today() - timedelta(days=7), date.today()
        start = parse_date(request.args.get("start"), start_default); end = parse_date(request.args.get("end"), end_default)
        name = request.args.get("name", "").strip(); employees = Employee.query.order_by(Employee.name).all()
        attendance_query = Attendance.query.join(Employee).filter(Attendance.work_date.between(start, end))
        leave_query = LeaveRecord.query.join(Employee).filter(LeaveRecord.end_date >= start, LeaveRecord.start_date <= end)
        if name: attendance_query = attendance_query.filter(Employee.name.contains(name)); leave_query = leave_query.filter(Employee.name.contains(name))
        records = attendance_query.order_by(Attendance.work_date.desc(), Employee.name).all()
        leaves = leave_query.order_by(LeaveRecord.start_date.desc()).all()
        edit_model = Attendance if section == "records" else LeaveRecord if section == "leave" else None
        edit_row = db.session.get(edit_model, safe_int(request.args.get("edit"))) if edit_model and request.args.get("edit") else None
        year_month = request.args.get("year_month", date.today().strftime("%Y-%m"))
        assignments = {row.employee_id: row for row in EmployeeShiftAssignment.query.filter_by(year_month=year_month).all()}
        values = {row.key: row.value for row in AppSetting.query.filter_by(section="attendance").all()}
        return render_template("attendance.html", section=section, employees=employees, records=records, leaves=leaves,
                               edit_row=edit_row, start=start, end=end, name=name, year_month=year_month,
                               assignments=assignments, values=values, today=date.today())

    @app.post("/attendance/leave/<int:item_id>/<action>")
    @login_required
    def attendance_leave_action(item_id: int, action: str):
        row = db.get_or_404(LeaveRecord, item_id)
        if action == "approve": row.status = "已核准"
        elif action == "revoke":
            row.status = "已銷假"
            timing = row.timing or LeaveTiming(leave_id=row.id); timing.revoked_at = datetime.utcnow(); db.session.add(timing)
        else: abort(404)
        log_action("請假", "審核" if action == "approve" else "銷假", str(item_id)); db.session.commit()
        return redirect(request.referrer or url_for("attendance", section="leave"))

    @app.post("/attendance/leave/approve-all")
    @login_required
    def attendance_leave_approve_all():
        start = parse_date(request.form.get("start"), date.today().replace(day=1))
        end = parse_date(request.form.get("end"), date.today())
        name = request.form.get("name", "").strip()
        query = LeaveRecord.query.join(Employee).filter(
            LeaveRecord.status == "待審核", LeaveRecord.end_date >= start, LeaveRecord.start_date <= end,
        )
        if name:
            query = query.filter(Employee.name.contains(name))
        pending = query.all()
        for row in pending:
            row.status = "已核准"
        count = len(pending)
        log_action("請假", "批次審核", f"{start}～{end}:{count}筆"); db.session.commit(); flash(f"已核准目前篩選範圍內的 {count} 筆待審請假。", "success")
        return redirect(url_for("attendance", section="leave"))

    @app.post("/attendance/fixed-break")
    @login_required
    @admin_required
    def attendance_fixed_break():
        break_start = parse_time(request.form.get("break_start"))
        break_end = parse_time(request.form.get("break_end"))
        require_time_order(break_start, break_end, "固定午休")
        if not break_start or not break_end:
            raise ValueError("請填寫完整的午休開始與結束時間。")
        save_setting("attendance", "lunch_start", break_start.strftime("%H:%M"))
        save_setting("attendance", "lunch_end", break_end.strftime("%H:%M"))
        log_action("差勤", "設定固定午休", f"{break_start:%H:%M}–{break_end:%H:%M}")
        db.session.commit()
        flash(f"固定午休時間已更新為 {break_start:%H:%M}–{break_end:%H:%M}。", "success")
        return redirect(url_for("attendance", section="records"))

    @app.route("/attendance.csv")
    @login_required
    def attendance_csv():
        start = parse_date(request.args.get("start"))
        end = parse_date(request.args.get("end"))
        name = request.args.get("name", "").strip()
        query = Attendance.query.join(Employee)
        if start:
            query = query.filter(Attendance.work_date >= start)
        if end:
            query = query.filter(Attendance.work_date <= end)
        if name:
            query = query.filter(Employee.name.contains(name))
        rows = query.order_by(Attendance.work_date.desc()).all()
        return csv_response("attendance.csv", ["日期","姓名","上班","下班","加班開始","加班結束","請假","備註"], [[r.work_date,r.employee.name,r.clock_in or "",r.clock_out or "",r.overtime_start or "",r.overtime_end or "","是" if r.has_leave else "否",r.notes] for r in rows])

    @app.route("/interviews", methods=["GET", "POST"])
    @login_required
    def interviews():
        if request.method == "POST":
            item_id = safe_int(request.form.get("item_id"))
            row = (db.session.get(Interviewee, item_id) or abort(404)) if item_id else Interviewee()
            row.name = request.form["name"].strip(); row.gender = request.form.get("gender", ""); row.phone = request.form.get("phone", "")
            row.city = request.form.get("city", ""); row.district = request.form.get("district", "")
            row.interview_date = parse_date(request.form.get("interview_date"), date.today()); row.status = request.form.get("status", "待面試")
            row.notes = request.form.get("notes", "")
            db.session.add(row)
            db.session.flush()
            profile = row.profile or InterviewProfile(interviewee_id=row.id)
            profile.nationality = request.form.get("nationality", "本國"); profile.id_no = request.form.get("id_no", "")
            profile.birth_date = parse_date(request.form.get("birth_date")); profile.address = request.form.get("address", "")
            profile.residence = request.form.get("residence", ""); profile.religion = request.form.get("religion", "")
            profile.education = request.form.get("education", ""); profile.disability = request.form.get("disability", "")
            profile.indigenous = request.form.get("indigenous", "否"); profile.languages = ",".join(request.form.getlist("languages"))
            profile.interview_content = request.form.get("interview_content", ""); db.session.add(profile)
            log_action("面試者", "編輯" if item_id else "新增", row.name)
            db.session.commit()
            flash("面試者資料已儲存。", "success")
            return redirect(url_for("interviews"))
        edit_row = db.session.get(Interviewee, safe_int(request.args.get("edit"))) if request.args.get("edit") else None
        return render_template("interviews.html", rows=Interviewee.query.order_by(Interviewee.interview_date.desc()).all(), edit_row=edit_row, today=date.today())

    @app.post("/interviews/delete-selected")
    @login_required
    def interviews_delete_selected():
        ids = [safe_int(value) for value in request.form.getlist("selected") if safe_int(value)]
        for row in Interviewee.query.filter(Interviewee.id.in_(ids)).all() if ids else []: db.session.delete(row)
        log_action("面試者", "批次刪除", str(len(ids))); db.session.commit(); flash(f"已刪除 {len(ids)} 筆面試者資料。", "success")
        return redirect(url_for("interviews"))

    @app.post("/interviews/<int:item_id>/convert")
    @login_required
    def interview_convert(item_id: int):
        row = db.get_or_404(Interviewee, item_id)
        if row.status == "已轉員工":
            flash("此面試者已轉入員工，不可重複轉入。", "error")
            return redirect(url_for("interviews"))
        code = request.form.get("code", "").strip() or f"EMP{row.id:05d}"
        if Employee.query.filter_by(code=code).first():
            flash("員工編號已存在。", "error")
            return redirect(url_for("interviews"))
        employee = Employee(code=code, name=row.name, gender=row.gender, phone=row.phone, role="居服員", category="居服", hire_date=date.today(), status="在職", notes=row.notes)
        db.session.add(employee)
        db.session.flush()
        profile = row.profile
        db.session.add(EmployeeProfile(employee_id=employee.id, city=row.city, district=row.district,
                                       id_no=profile.id_no if profile else "", birth_date=profile.birth_date if profile else None,
                                       nationality=profile.nationality if profile else "本國"))
        row.status = "已轉員工"
        log_action("面試者", "轉入員工", row.name)
        db.session.commit()
        flash("面試者已轉入員工管理。", "success")
        return redirect(url_for("employee_detail", item_id=employee.id))

    @app.route("/health/<record_type>", methods=["GET", "POST"])
    @login_required
    def health_records(record_type: str):
        if record_type == "employee":
            employee_id = 0
            referrer = urlsplit(request.referrer or "")
            parts = [part for part in referrer.path.split("/") if part]
            if len(parts) == 2 and parts[0] == "employees" and parts[1].isdigit():
                employee_id = safe_int(parts[1])
            return redirect(url_for("health_records", record_type="temperature", employee_id=employee_id or None))
        names = {"covid":"COVID疫苗紀錄","flu":"流感疫苗紀錄","pcv":"肺炎鏈球菌疫苗紀錄","tocc":"TOCC","footprint":"足跡","temperature":"體溫"}
        if record_type not in names: abort(404)
        title = names.get(record_type, "防疫紀錄")
        if record_type == "tocc":
            if request.method != "GET" and request.method != "HEAD":
                abort(405)
            anchor = parse_date(request.args.get("week"), date.today())
            start = anchor - timedelta(days=(anchor.weekday() + 1) % 7)
            days = [start + timedelta(days=i) for i in range(7)]
            completed = {(kind, person_id, day) for kind, person_id, day in db.session.query(
                EntityDocument.entity_type, EntityDocument.entity_id, EntityDocument.recorded_on
            ).filter(EntityDocument.kind == "tocc-record", EntityDocument.recorded_on.between(start, days[-1]))}
            people = {"employee": Employee.query.filter_by(status="在職").order_by(Employee.code).all(),
                      "client": Client.query.filter_by(status="服務中").order_by(Client.case_no).all()}
            for key, model in (("employee", Employee), ("client", Client)):
                historic = {pid for kind, pid, _ in completed if kind == key} - {p.id for p in people[key]}
                if historic:
                    people[key].extend(model.query.filter(model.id.in_(historic)).all())
            return render_template("health_records_parity.html", record_type=record_type, names=names,
                week_start=start, week_end=days[-1], days=days, people=people, completed=completed, today=date.today(),
                previous_week_url=url_for("health_records", record_type="tocc", week=start-timedelta(days=7)),
                next_week_url=url_for("health_records", record_type="tocc", week=start+timedelta(days=7)),
                today_week_url=url_for("health_records", record_type="tocc"))
        if request.method == "POST":
            item_id = safe_int(request.form.get("item_id"))
            row = (db.session.get(HealthRecord, item_id) or abort(404)) if item_id else HealthRecord()
            if item_id and row.record_type != record_type:
                abort(404)
            client_id = safe_int(request.form.get("client_id")) or None
            employee_id = safe_int(request.form.get("employee_id")) or None
            if bool(client_id) == bool(employee_id):
                raise ValueError("防疫或量測紀錄必須且只能指定一位個案或員工。")
            if client_id:
                db.get_or_404(Client, client_id)
            if employee_id:
                db.get_or_404(Employee, employee_id)
            row.client_id = client_id
            row.employee_id = employee_id
            row.record_type = record_type
            row.recorded_on = parse_date(request.form.get("recorded_on"), date.today())
            row.brand = request.form.get("brand", "")
            row.value = request.form.get("value", "")
            row.status = request.form.get("status", "")
            row.notes = request.form.get("notes", "")
            if record_type == "temperature":
                temperature = safe_float(row.value)
                if temperature is None or not 30 <= temperature <= 45:
                    raise ValueError("體溫必須介於 30°C 到 45°C。")
                row.status = "異常" if temperature >= 37.5 else "正常"
            db.session.add(row)
            db.session.flush()
            upload = request.files.get("photo")
            if upload and upload.filename:
                allowed_types = {"image/jpeg", "image/png", "image/webp", "application/pdf"}
                if (upload.mimetype or "").lower() not in allowed_types:
                    raise ValueError("照片／附件僅支援 JPG、PNG、WebP 或 PDF。")
                attachment_data = upload.read()
                if len(attachment_data) > 10 * 1024 * 1024:
                    raise ValueError("照片／附件不可超過 10 MB。")
                document = EntityDocument.query.filter_by(entity_type="health", entity_id=row.id, kind="photo").order_by(EntityDocument.id.desc()).first()
                if not document:
                    document = EntityDocument(entity_type="health", entity_id=row.id, kind="photo")
                    db.session.add(document)
                document.title = f"{title}附件"
                document.recorded_on = row.recorded_on
                document.status = "已上傳"
                document.content = row.notes or ""
                document.attachment_name = upload.filename
                document.attachment_type = upload.mimetype or "application/octet-stream"
                document.attachment_data = attachment_data
                document.created_by = current_user.name
            log_action("防疫紀錄", "編輯" if item_id else "新增", title)
            db.session.commit()
            flash("防疫紀錄已儲存。", "success")
            return redirect(url_for("health_records", record_type=record_type,
                                    week=row.recorded_on if record_type in ("footprint","temperature") else None))
        records = HealthRecord.query.filter_by(record_type=record_type).order_by(HealthRecord.recorded_on.desc(), HealthRecord.id.desc()).all()
        latest_by_client = {}
        records_by_client = {}
        for row in records:
            if row.client_id:
                records_by_client.setdefault(row.client_id, []).append(row)
                if row.client_id not in latest_by_client:
                    latest_by_client[row.client_id] = row
        client_query = Client.query.outerjoin(ClientProfile)
        if request.args.get("case_no"): client_query = client_query.filter(Client.case_no.contains(request.args.get("case_no")))
        if request.args.get("name"): client_query = client_query.filter(Client.name.contains(request.args.get("name")))
        client_status = request.args.get("client_status")
        if not client_status:
            client_query = client_query.filter(Client.status == "服務中")
        elif client_status != "all":
            client_query = client_query.filter(Client.status == client_status)
        if request.args.get("category"): client_query = client_query.filter(ClientProfile.category.contains(request.args.get("category")))
        clients = client_query.order_by(Client.id).all()
        vaccine_rows = [{"client": client, "record": latest_by_client.get(client.id), "records": records_by_client.get(client.id, [])} for client in clients]
        if request.args.get("shot_status"):
            wanted = request.args.get("shot_status")
            vaccine_rows = [item for item in vaccine_rows if ((item["record"].status if item["record"] else "尚未施打") == wanted)]
        if request.args.get("brand"): vaccine_rows = [item for item in vaccine_rows if any(request.args.get("brand") in (record.brand or "") for record in item["records"])]
        if request.args.get("shot_date"):
            shot_date = parse_date(request.args.get("shot_date"))
            vaccine_rows = [item for item in vaccine_rows if any(record.recorded_on == shot_date for record in item["records"])]
        if request.args.get("notes"):
            needle = request.args.get("notes").strip()
            vaccine_rows = [item for item in vaccine_rows if any(needle in (record.notes or "") for record in item["records"])]
        edit_row = db.session.get(HealthRecord, safe_int(request.args.get("edit"))) if request.args.get("edit") else None
        if edit_row and edit_row.record_type != record_type:
            abort(404)
        categories = sorted({value for value, in db.session.query(ClientProfile.category).filter(ClientProfile.category != "").distinct().all() if value})
        vaccinated = sum(1 for item in vaccine_rows if item["record"] and item["record"].status == "已施打")
        page = max(safe_int(request.args.get("page"), 1), 1)
        per_page = 50
        vaccine_total = len(vaccine_rows)
        page_count = max(1, (vaccine_total + per_page - 1) // per_page)
        page = min(page, page_count)
        vaccine_page_rows = vaccine_rows[(page - 1) * per_page:page * per_page]
        health_documents = {}
        record_ids = [record.id for item in vaccine_page_rows for record in item["records"]]
        if record_ids:
            health_documents = {record.entity_id: record for record in EntityDocument.query.filter(
                EntityDocument.entity_type == "health", EntityDocument.kind == "photo",
                EntityDocument.entity_id.in_(record_ids)
            ).order_by(EntityDocument.id.desc()).all()}

        week_anchor = parse_date(request.args.get("week"), date.today())
        week_start = week_anchor - timedelta(days=(week_anchor.weekday() + 1) % 7)
        week_days = [week_start + timedelta(days=index) for index in range(7)]
        week_end = week_days[-1]
        monitored_employee_ids = [entity_id for entity_id, in db.session.query(ExternalRecord.entity_id).filter(
            ExternalRecord.entity_type == "employee",
            ExternalRecord.source_system == "Luna",
            ExternalRecord.source_id.like("health-active-employee:%"),
        ).all()]
        active_employees = (
            Employee.query.filter(Employee.id.in_(monitored_employee_ids)).order_by(Employee.id).all()
            if monitored_employee_ids
            else Employee.query.filter(Employee.status == "在職").order_by(Employee.id).all()
        )
        week_records = [row for row in records if week_start <= row.recorded_on <= week_end]
        schedules_by_day = {day: [] for day in week_days}
        if record_type == "temperature":
            for schedule in Schedule.query.filter(Schedule.service_date >= week_start, Schedule.service_date <= week_end).order_by(Schedule.service_date, Schedule.start_time).all():
                schedules_by_day[schedule.service_date].append(schedule)
        footprints = employee_footprints(week_start, week_end + timedelta(days=1)) if record_type=="footprint" else []
        weekly = []
        for day in week_days:
            employee_records = [row for row in week_records if row.recorded_on == day and row.employee_id]
            client_records = [row for row in week_records if row.recorded_on == day and row.client_id]
            expected_employees = active_employees if day <= date.today() else []
            day_docs = [(doc,person) for doc,person in footprints if doc.recorded_on == day]
            employee_record_ids = {row.employee_id for row in employee_records} | {person.id for _,person in day_docs}
            expected_clients = []
            if record_type == "temperature" and day <= date.today():
                expected_clients = list({row.client_id: row.client for row in schedules_by_day[day]}.values())
            client_record_ids = {row.client_id for row in client_records}
            weekly.append({
                "date": day,
                "employee_records": employee_records, "footprints": day_docs,
                "employee_count": len(employee_record_ids), "client_count": len(client_record_ids),
                "employee_missing": [employee for employee in expected_employees if employee.id not in employee_record_ids],
                "client_records": client_records,
                "client_missing": [client for client in expected_clients if client.id not in client_record_ids],
            })
        previous_week_url = url_for("health_records", record_type=record_type, week=week_start - timedelta(days=7))
        next_week_url = url_for("health_records", record_type=record_type, week=week_start + timedelta(days=7))
        today_week_url = url_for("health_records", record_type=record_type)
        return render_template("health_records_parity.html", title=title, record_type=record_type, names=names,
                               vaccine=record_type in ("covid","flu","pcv"), vaccine_rows=vaccine_page_rows, records=records,
                               clients=Client.query.order_by(Client.id).all(), employees=Employee.query.order_by(Employee.id).all(),
                               edit_row=edit_row, categories=categories, vaccinated=vaccinated, today=date.today(),
                               vaccine_total=vaccine_total, page=page, page_count=page_count, per_page=per_page,
                               health_documents=health_documents,
                               weekly=weekly, week_start=week_start, week_end=week_end,
                               previous_week_url=previous_week_url, next_week_url=next_week_url,
                               today_week_url=today_week_url)

    @app.route("/health/<record_type>.csv")
    @login_required
    def health_csv(record_type: str):
        if record_type == "tocc":
            documents = EntityDocument.query.filter_by(kind="tocc-record").order_by(EntityDocument.recorded_on.desc()).all()
            people = {"employee":dict(db.session.query(Employee.id,Employee.name).all()), "client":dict(db.session.query(Client.id,Client.name).all())}
            fields = CLIENT_DOCUMENT_FIELDS["tocc-record"][:3] + EMPLOYEE_DOCUMENT_FIELDS["tocc-record"]
            rows = []
            for doc in documents:
                data = _document_payload(doc.content)
                rows.append([doc.recorded_on,"員工" if doc.entity_type=="employee" else "個案",
                             people.get(doc.entity_type,{}).get(doc.entity_id, ""),
                             *[data["fields"].get(f[0],"") for f in fields], data["notes"]])
            return csv_response("health-tocc.csv",["填表日期","身分","姓名",*[f[1] for f in fields],"九、備註"],rows)
        if record_type not in {"covid", "flu", "pcv", "footprint", "temperature"}:
            abort(404)
        rows = HealthRecord.query.filter_by(record_type=record_type).order_by(HealthRecord.recorded_on.desc()).all()
        return csv_response(f"health-{record_type}.csv", ["個案","員工","日期","狀態","廠牌","數值或地點","備註"], [[r.client.name if r.client else "",r.employee.name if r.employee else "",r.recorded_on,r.status,r.brand,r.value,r.notes] for r in rows])

    @app.route("/parameters", defaults={"section": "service-time"}, methods=["GET", "POST"])
    @app.route("/parameters/<section>", methods=["GET", "POST"])
    @login_required
    @admin_required
    def parameters(section: str):
        if section not in {"service-time", "holidays", "closing", "custom", "log"}: abort(404)
        if request.method == "POST":
            action = request.form.get("action")
            if action == "holiday":
                item_id = safe_int(request.form.get("item_id")); row = (db.session.get(HolidaySetting, item_id) or abort(404)) if item_id else HolidaySetting()
                row.holiday_date = parse_date(request.form.get("holiday_date"), date.today()); row.name = request.form["name"]; row.holiday_type = request.form.get("holiday_type", "國定假日")
                db.session.add(row)
            elif action == "service_time":
                row = db.get_or_404(ServiceItem, safe_int(request.form.get("item_id")))
                row.unit_minutes = safe_int(request.form.get("unit_minutes"), row.unit_minutes)
                if "regional_price" in request.form:
                    price = request.form["regional_price"].strip()
                    if price and not re.fullmatch(r"\d{1,8}",price):
                        raise ValueError("原民／離島單價須為非負整數。")
                    save_setting("regional-price",str(row.id),price)
                save_setting("service_time_alert", str(row.id), request.form.get("alert_minutes", str(row.unit_minutes)))
            elif action == "toggle_close":
                row = db.get_or_404(CloseAccountSetting, safe_int(request.form.get("item_id")))
                row.closed = not row.closed
                row.closed_by = current_user.name
                row.closed_at = datetime.utcnow()
            elif action == "custom_setting":
                key = request.form.get("key", "").strip()
                if not key:
                    raise ValueError("請輸入客製化設定名稱。")
                save_setting("custom", key, request.form.get("value", ""))
            else:
                if section != "closing":
                    abort(400)
                row = CloseAccountSetting.query.filter_by(year_month=request.form["year_month"]).first() or CloseAccountSetting(year_month=request.form["year_month"])
                row.closed = True; row.closed_by = current_user.name; row.closed_at = datetime.utcnow()
                db.session.add(row)
            log_action("機構參數", "新增", action or "close")
            db.session.commit()
            flash("機構參數已儲存。", "success")
            return redirect(url_for("parameters", section=section))
        year = safe_int(request.args.get("year"), date.today().year)
        holidays = HolidaySetting.query.filter(HolidaySetting.holiday_date >= date(year,1,1), HolidaySetting.holiday_date < date(year+1,1,1)).order_by(HolidaySetting.holiday_date).all()
        closings = CloseAccountSetting.query.order_by(CloseAccountSetting.year_month.desc()).all()
        alerts = {safe_int(r.key): r.value for r in AppSetting.query.filter_by(section="service_time_alert").all()}
        holiday_edit = db.session.get(HolidaySetting, safe_int(request.args.get("edit"))) if request.args.get("edit") else None
        service_edit_id = safe_int(request.args.get("edit_service"))
        code_q = request.args.get("code", ""); name_q = request.args.get("name", ""); item_query = ServiceItem.query
        if code_q: item_query = item_query.filter(ServiceItem.code.contains(code_q))
        if name_q: item_query = item_query.filter(ServiceItem.name.contains(name_q))
        custom_settings = AppSetting.query.filter_by(section="custom").order_by(AppSetting.key).all()
        audit_rows = AuditLog.query.order_by(AuditLog.created_at.desc()).limit(200).all()
        return render_template("parameters.html", section=section, holidays=holidays, closings=closings, items=item_query.order_by(ServiceItem.code).all(), alerts=alerts, regional_prices={r.key:r.value for r in AppSetting.query.filter_by(section="regional-price")}, year=year, holiday_edit=holiday_edit, service_edit_id=service_edit_id, custom_settings=custom_settings, audit_rows=audit_rows, today=date.today())

    @app.post("/parameters/holiday/<int:item_id>/delete")
    @login_required
    @admin_required
    def parameter_holiday_delete(item_id: int):
        db.session.delete(db.get_or_404(HolidaySetting, item_id)); db.session.commit(); flash("假日已刪除。", "success")
        return redirect(url_for("parameters", section="holidays"))

    @app.post("/parameters/closing/<int:item_id>/delete")
    @login_required
    @admin_required
    def parameter_closing_delete(item_id: int):
        db.session.delete(db.get_or_404(CloseAccountSetting, item_id)); db.session.commit(); flash("關帳設定已刪除。", "success")
        return redirect(url_for("parameters", section="closing"))

    @app.post("/parameters/custom/<int:item_id>/delete")
    @login_required
    @admin_required
    def parameter_custom_delete(item_id: int):
        row = db.get_or_404(AppSetting, item_id)
        if row.section != "custom":
            abort(404)
        db.session.delete(row)
        log_action("機構參數", "刪除客製化設定", row.key)
        db.session.commit()
        flash("客製化設定已刪除。", "success")
        return redirect(url_for("parameters", section="custom"))

    @app.post("/manage/<module>/<int:item_id>/delete")
    @login_required
    @admin_required
    def managed_delete(module: str, item_id: int):
        models = {"calendar":CalendarEvent,"visit":VisitRecord,"form":FormRecord,"contract":Contract,"attendance":Attendance,"leave":LeaveRecord,"shift_assignment":EmployeeShiftAssignment,"interview":Interviewee,"health":HealthRecord,"payroll":PayrollSetting,"feedback":SatisfactionFeedback,"report":ReportJob}
        model = models.get(module)
        if not model:
            flash("不支援的刪除類型。", "error")
            return redirect(url_for("dashboard"))
        row = db.session.get(model, item_id)
        if row:
            if module == "visit":
                AppSetting.query.filter_by(section="visit-review", key=str(item_id)).delete(synchronize_session=False)
            elif module == "health":
                ExternalRecord.query.filter_by(entity_type="health", entity_id=item_id).delete(synchronize_session=False)
                EntityDocument.query.filter_by(entity_type="health", entity_id=item_id).delete(synchronize_session=False)
            db.session.delete(row)
            log_action(module, "刪除", str(item_id))
            db.session.commit()
            flash("資料已刪除。", "success")
        if module == "health":
            return redirect(request.referrer or url_for("health_records", record_type="covid"))
        return redirect(request.referrer or url_for("dashboard"))

    @app.route("/location")
    @login_required
    def location_manager():
        selected_date = parse_date(request.args.get("date"), date.today())
        q = request.args.get("q", "").strip()
        supervisor_mode = request.args.get("supervisor_mode", "client")
        selected_supervisors = [value for value in request.args.getlist("supervisor") if value]
        schedule_query = Schedule.query.join(Client).join(Employee).filter(Schedule.service_date == selected_date)
        if q:
            schedule_query = schedule_query.filter(db.or_(Client.name.contains(q), Client.case_no.contains(q), Client.address.contains(q), Employee.name.contains(q)))
        if selected_supervisors:
            schedule_query = schedule_query.filter(Client.main_supervisor.in_(selected_supervisors) if supervisor_mode == "client" else Employee.supervisor.in_(selected_supervisors))
        schedules_today = schedule_query.order_by(Schedule.start_time).all()
        completed = [row for row in schedules_today if row.status in ("已簽退", "已完成")]
        unfinished = [row for row in schedules_today if row.status not in ("已簽退", "已完成")]
        service_profiles_query = ClientProfile.query.join(Client).filter(Client.status == "服務中", ClientProfile.latitude.isnot(None), ClientProfile.longitude.isnot(None))
        if q:
            service_profiles_query = service_profiles_query.filter(db.or_(Client.name.contains(q), Client.case_no.contains(q), Client.address.contains(q)))
        if selected_supervisors and supervisor_mode == "client":
            service_profiles_query = service_profiles_query.filter(Client.main_supervisor.in_(selected_supervisors))
        service_profiles = service_profiles_query.order_by(Client.id).all()
        employee_profiles_query = EmployeeProfile.query.join(Employee).filter(Employee.status == "在職", EmployeeProfile.latitude.isnot(None), EmployeeProfile.longitude.isnot(None))
        if q:
            employee_profiles_query = employee_profiles_query.filter(db.or_(Employee.name.contains(q), Employee.code.contains(q), Employee.address.contains(q)))
        if selected_supervisors and supervisor_mode == "employee":
            employee_profiles_query = employee_profiles_query.filter(Employee.supervisor.in_(selected_supervisors))
        employee_profiles = employee_profiles_query.order_by(Employee.id).all()
        raw_points = []
        institution = Institution.query.first()
        if service_profiles:
            center_lat = sum(profile.latitude for profile in service_profiles) / len(service_profiles)
            center_lng = sum(profile.longitude for profile in service_profiles) / len(service_profiles)
            raw_points.append({"kind": "service", "name": institution.name if institution else "服務據點", "code": "",
                               "lat": center_lat, "lng": center_lng,
                               "url": url_for("settings"), "address": "機構服務範圍中心"})
        for row in schedules_today:
            profile = row.client.profile
            if profile and profile.latitude is not None and profile.longitude is not None:
                raw_points.append({"kind": "client", "name": row.client.name, "code": row.client.case_no,
                                   "lat": profile.latitude, "lng": profile.longitude,
                                   "url": url_for("client_detail", item_id=row.client_id), "address": row.client.address})
                if row.status not in ("已簽退", "已完成"):
                    raw_points.append({"kind": "unfinished", "name": row.client.name, "code": row.client.case_no,
                                       "lat": profile.latitude, "lng": profile.longitude,
                                       "url": url_for("schedule_form", item_id=row.id), "address": row.client.address})
        for profile in employee_profiles:
            raw_points.append({"kind": "employee", "name": profile.employee.name, "code": profile.employee.code,
                               "lat": profile.latitude, "lng": profile.longitude,
                               "url": url_for("employee_detail", item_id=profile.employee_id), "address": profile.employee.address})
        latitudes = [point["lat"] for point in raw_points]
        longitudes = [point["lng"] for point in raw_points]
        lat_min, lat_max = (min(latitudes), max(latitudes)) if latitudes else (22.5, 22.8)
        lng_min, lng_max = (min(longitudes), max(longitudes)) if longitudes else (120.1, 120.5)
        lat_span, lng_span = max(lat_max - lat_min, .01), max(lng_max - lng_min, .01)
        for point in raw_points:
            point["top"] = 5 + ((lat_max - point["lat"]) / lat_span) * 90
            point["left"] = 5 + ((point["lng"] - lng_min) / lng_span) * 90
        client_supervisors = sorted({value for value, in db.session.query(Client.main_supervisor).filter(Client.main_supervisor != "").distinct().all() if value})
        employee_supervisors = sorted({value for value, in db.session.query(Employee.supervisor).filter(Employee.supervisor != "").distinct().all() if value})
        service_clients = list({row.client_id: row.client for row in schedules_today}.values())
        return render_template("location.html", selected_date=selected_date, schedules=schedules_today,
                               completed=completed, unfinished=unfinished, points=raw_points,
                               service_profiles=service_profiles, employee_profiles=employee_profiles,
                               service_clients=service_clients,
                               supervisor_mode=supervisor_mode, selected_supervisors=selected_supervisors,
                               client_supervisors=client_supervisors, employee_supervisors=employee_supervisors, q=q)

    @app.route("/evaluations", defaults={"section": "overview"}, methods=["GET", "POST"])
    @app.route("/evaluations/<section>", methods=["GET", "POST"])
    @login_required
    def evaluations(section: str):
        if section not in {"overview", "evaluation"}: abort(404)
        template_names = ["開案表","督導訪視紀錄表單","需求評估紀錄表","個案照顧問題與預設照顧目標","簡易心智狀態問卷調查表(SPMSQ)","心情溫度計","服務異動申請單","居服員服務品質訪視調查稽核表","派班單","長期照顧服務核銷清冊","個案轉介單","個案研討紀錄","居家服務個案結案表","居家服務個案照護計畫","照服員職前訓練課程表","居服督導員職前訓練課程表","居家服務員考核","照服員個督紀錄表","居家督導員個督紀錄表","申訴表","團體督導會議紀錄表","個案服務督導紀錄表","意見反應暨申訴單","ADLs","IADLs","家庭照顧者身心狀況評估量表","意見反應暨申訴處理紀錄表","居家環境安全評估表"]
        evaluation_names = ["資源窗口聯繫","申訴表","團體督導會議紀錄表","個案服務督導紀錄表","意見反應暨申訴單","意見反應暨申訴處理紀錄表","居家環境安全評估表"]
        choices = evaluation_names if section == "evaluation" else template_names
        if request.method == "POST":
            if request.form.get("action") == "export":
                selected = request.form.get("form_type", choices[0]); year_month = request.form.get("year_month", date.today().strftime("%Y-%m"))
                db.session.add(ReportJob(report_type=f"機構表單-{selected}", year_month=year_month, filters=json.dumps({"supervisor": request.form.get("supervisor", "")}, ensure_ascii=False), created_by=current_user.name))
                log_action("機構評鑑", "匯出報告", selected); db.session.commit(); flash("評鑑報告已產生。", "success")
                return redirect(url_for("evaluations", section=section, template=selected))
            client_id = safe_int(request.form.get("client_id"))
            db.get_or_404(Client, client_id)
            row = FormRecord(client_id=client_id, form_type=request.form.get("form_type", template_names[0]), filled_on=parse_date(request.form.get("filled_on"), date.today()), next_review_on=parse_date(request.form.get("next_review_on")), filled_by=current_user.name, status=request.form.get("status", "已完成"), content=request.form.get("content", ""))
            db.session.add(row)
            log_action("機構評鑑", "建立表單", row.form_type)
            db.session.commit()
            flash("評鑑表單已建立。", "success")
            return redirect(url_for("evaluations", section=section))
        selected = request.args.get("template", choices[0])
        if selected not in choices:
            abort(404)
        rows = FormRecord.query.filter_by(form_type=selected).order_by(FormRecord.filled_on.desc()).all()
        jobs = ReportJob.query.filter_by(report_type=f"機構表單-{selected}").order_by(ReportJob.created_at.desc()).all()
        supervisors = sorted({value for value, in db.session.query(Client.main_supervisor).filter(Client.main_supervisor != "").distinct().all() if value})
        return render_template("evaluations.html", section=section, templates=choices, selected=selected, rows=rows, clients=Client.query.order_by(Client.name).all(), jobs=jobs, supervisors=supervisors, today=date.today())

    @app.route("/analytics/<view>")
    @login_required
    def analytics(view: str):
        labels = {"enterprise-overview":"企業總覽","employee-overview":"員工總覽","case-overview":"個案總覽","operation-trends":"營運趨勢","operation-analysis":"營運分析"}
        if view not in labels:
            abort(404)
        title = labels[view]
        active_clients = Client.query.filter_by(status="服務中").count()
        active_employees = Employee.query.filter_by(status="在職").count()
        all_records = ServiceRecord.query.all()
        total_minutes = sum(record.minutes for record in all_records)
        revenue = sum(record.quantity * record.service_item.price for record in all_records)
        cms = [{"label": f"第{i}級", "value": Client.query.filter_by(cms_level=f"第{i}級").count()} for i in range(1, 9)]
        roles = [{"label": role, "value": Employee.query.filter(Employee.role.contains(role), Employee.status == "在職").count()} for role in ["居服員","督導員","行政人員","護理師","管理員"]]
        client_statuses = [
            {"label": status or "未設定", "value": count}
            for status, count in db.session.query(Client.status, db.func.count(Client.id)).group_by(Client.status).order_by(db.func.count(Client.id).desc()).all()
        ]
        employee_statuses = [
            {"label": status or "未設定", "value": count}
            for status, count in db.session.query(Employee.status, db.func.count(Employee.id)).group_by(Employee.status).order_by(db.func.count(Employee.id).desc()).all()
        ]
        districts = [
            {"label": district, "value": count}
            for district, count in db.session.query(ClientProfile.district, db.func.count(ClientProfile.id))
            .filter(ClientProfile.district != "").group_by(ClientProfile.district)
            .order_by(db.func.count(ClientProfile.id).desc()).limit(12).all()
        ]
        service_usage = [
            {"code": code, "name": name, "count": count, "minutes": minutes or 0}
            for code, name, count, minutes in db.session.query(
                ServiceItem.code, ServiceItem.name, db.func.count(ServiceRecord.id), db.func.sum(ServiceRecord.minutes),
            ).join(ServiceRecord, ServiceRecord.service_item_id == ServiceItem.id)
            .group_by(ServiceItem.id).order_by(db.func.count(ServiceRecord.id).desc()).limit(15).all()
        ]
        employee_workload = [
            {"name": name, "services": count, "minutes": minutes or 0}
            for name, count, minutes in db.session.query(
                Employee.name, db.func.count(ServiceRecord.id), db.func.sum(ServiceRecord.minutes),
            ).outerjoin(ServiceRecord, ServiceRecord.employee_id == Employee.id)
            .filter(Employee.status == "在職").group_by(Employee.id)
            .order_by(db.func.coalesce(db.func.sum(ServiceRecord.minutes), 0).desc()).limit(15).all()
        ]
        # 營運分析頁面使用與仁寶相同的「統計粒度＋日期區間」模型。
        # 先以月份為預設（目前月份往前六個月），再將八組排行一次算好交給畫面，
        # 避免只顯示幾個摘要數字而無法追查服務項目。
        analysis_start = date.today().replace(day=1)
        analysis_start = analysis_start - timedelta(days=180)
        analysis_start = analysis_start.replace(day=1)
        analysis_end = (date.today().replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        analysis_granularity = request.args.get("granularity", "month")
        raw_start = request.args.get("start", "")
        raw_end = request.args.get("end", "")
        if raw_start:
            parsed_start = datetime.strptime(raw_start, "%Y-%m").date() if len(raw_start) == 7 else parse_date(raw_start)
            if parsed_start:
                analysis_start = parsed_start.replace(day=1) if len(raw_start) == 7 else parsed_start
        if raw_end:
            parsed_end = datetime.strptime(raw_end, "%Y-%m").date() if len(raw_end) == 7 else parse_date(raw_end)
            if parsed_end:
                if len(raw_end) == 7:
                    analysis_end = (parsed_end.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
                else:
                    analysis_end = parsed_end
        if analysis_end < analysis_start:
            analysis_start, analysis_end = analysis_end, analysis_start
        scoped_schedules = [row for row in Schedule.query.all() if analysis_start <= row.service_date <= analysis_end]
        scoped_records = [row for row in ServiceRecord.query.all() if analysis_start <= row.service_date <= analysis_end]

        def scheduled_minutes(row: Schedule) -> int:
            if not row.start_time or not row.end_time:
                return 0
            value = int((datetime.combine(row.service_date, row.end_time) - datetime.combine(row.service_date, row.start_time)).total_seconds() / 60)
            return value if value > 0 else value + 24 * 60

        def rank_rows(kind: str) -> list[dict]:
            buckets: dict[int, dict] = {}
            if kind.startswith("scheduled"):
                for row in scoped_schedules:
                    item = row.service_item
                    if not item:
                        continue
                    bucket = buckets.setdefault(item.id, {"code": item.code, "name": item.name, "count": 0, "minutes": 0, "amount": 0})
                    bucket["count"] += row.quantity or 1
                    bucket["minutes"] += scheduled_minutes(row) * (row.quantity or 1)
                    bucket["amount"] += (row.quantity or 1) * (item.price or 0)
            else:
                for row in scoped_records:
                    item = row.service_item
                    if not item:
                        continue
                    bucket = buckets.setdefault(item.id, {"code": item.code, "name": item.name, "count": 0, "minutes": 0, "amount": 0})
                    bucket["count"] += row.quantity or 1
                    bucket["minutes"] += row.minutes or 0
                    bucket["amount"] += (row.quantity or 1) * (item.price or 0)
            return sorted(buckets.values(), key=lambda value: (-value["count"], value["code"]))[:10]

        scheduled_rank = rank_rows("scheduled")
        actual_rank = rank_rows("actual")
        analysis_metrics = [
            {"title": "排班次數", "subtitle": "排班服務項目排行", "unit": "次", "rows": scheduled_rank, "field": "count"},
            {"title": "服務次數", "subtitle": "實際服務項目排行", "unit": "次", "rows": actual_rank, "field": "count"},
            {"title": "排班時數", "subtitle": "排班服務項目排行", "unit": "分鐘", "rows": scheduled_rank, "field": "minutes"},
            {"title": "服務時數", "subtitle": "實際服務項目排行", "unit": "分鐘", "rows": actual_rank, "field": "minutes"},
            {"title": "排班金額", "subtitle": "排班服務項目預估營收排行", "unit": "元", "rows": scheduled_rank, "field": "amount"},
            {"title": "服務金額", "subtitle": "實際服務項目實際營收排行", "unit": "元", "rows": actual_rank, "field": "amount"},
        ]
        scheduled_total = sum(row["count"] for row in scheduled_rank)
        actual_total = sum(row["count"] for row in actual_rank)
        analysis_metrics.extend([
            {"title": "排班執行率", "subtitle": "服務項目執行率排行 (實際執行數/排班數)", "unit": "%", "rows": [{**row, "rate": round((next((x["count"] for x in actual_rank if x["code"] == row["code"]), 0) / row["count"] * 100), 1) if row["count"] else 0} for row in scheduled_rank], "field": "rate"},
            {"title": "金額達成率", "subtitle": "服務項目營收達成率排行 (實際營收/預估營收)", "unit": "%", "rows": [{**row, "rate": round((next((x["amount"] for x in actual_rank if x["code"] == row["code"]), 0) / row["amount"] * 100), 1) if row["amount"] else 0} for row in scheduled_rank], "field": "rate"},
        ])
        months = []
        anchor = date.today().replace(day=1)
        for offset in range(11, -1, -1):
            year = anchor.year
            month = anchor.month - offset
            while month <= 0:
                year -= 1
                month += 12
            key = f"{year:04d}-{month:02d}"
            scheduled = Schedule.query.filter(db.func.strftime("%Y-%m", Schedule.service_date) == key).count()
            records = ServiceRecord.query.filter(db.func.strftime("%Y-%m", ServiceRecord.service_date) == key).all()
            completed = len({record.schedule_id for record in records if record.schedule_id}) + sum(1 for record in records if not record.schedule_id)
            months.append({"label": key, "scheduled": scheduled, "completed": completed, "minutes": sum(r.minutes for r in records), "revenue": sum(r.quantity * r.service_item.price for r in records)})
        total_schedules = Schedule.query.count()
        completed_schedules = Schedule.query.filter_by(status="已簽退").count()
        current_month_start = date.today().replace(day=1)
        current_month_end = (current_month_start.replace(day=28) + timedelta(days=4)).replace(day=1)
        month_schedules = [row for row in Schedule.query.all() if current_month_start <= row.service_date < current_month_end]
        month_records = [row for row in ServiceRecord.query.all() if current_month_start <= row.service_date < current_month_end]
        employee_profiles = [row.profile for row in Employee.query.filter_by(status="在職").all() if row.profile]
        client_profiles = [row.profile for row in Client.query.filter_by(status="服務中").all() if row.profile]
        employee_gender = [{"label": label, "value": sum(1 for row in Employee.query.filter_by(status="在職").all() if gender_label(row.gender) == label)} for label in ["男性", "女性"]]
        case_gender = [{"label": label, "value": sum(1 for row in Client.query.filter_by(status="服務中").all() if row.gender == label)} for label in ["男性", "女性"]]
        employee_job_types = [{"label": label, "value": sum(1 for row in employee_profiles if getattr(row, "job_type", "") == label)} for label in ["全職", "兼職"]]
        employee_age = [{"label": label, "value": 0} for label in ["20歲以下", "21-30歲", "31-40歲", "41-50歲", "51-60歲", "61歲以上"]]
        case_age = [{"label": label, "value": 0} for label in ["20歲以下", "21-40歲", "41-60歲", "61-80歲", "81歲以上"]]
        for profile in employee_profiles:
            if profile.birth_date:
                age = max(0, (date.today() - profile.birth_date).days // 365)
                index = 0 if age <= 20 else 1 if age <= 30 else 2 if age <= 40 else 3 if age <= 50 else 4 if age <= 60 else 5
                employee_age[index]["value"] += 1
        for profile in client_profiles:
            if profile.birth_date:
                age = max(0, (date.today() - profile.birth_date).days // 365)
                index = 0 if age <= 20 else 1 if age <= 40 else 2 if age <= 60 else 3 if age <= 80 else 4
                case_age[index]["value"] += 1
        disability_levels = [{"label": label, "value": Client.query.filter_by(status="服務中").filter(Client.disability.contains(label)).count()} for label in ["無", "輕度", "中度", "重度", "極重度"]]
        stats = {
            "active_clients": active_clients, "total_clients": Client.query.count(),
            "active_employees": active_employees, "total_employees": Employee.query.count(),
            "hours": round(total_minutes / 60, 1), "revenue": revenue,
            "pending": Schedule.query.filter(Schedule.status.in_(["尚未執行", "請假申請中"])).count(),
            "schedules": total_schedules, "completed": completed_schedules,
            "completion_rate": round(completed_schedules / total_schedules * 100, 1) if total_schedules else 0,
            "attendance": Attendance.query.count(), "leave": LeaveRecord.query.filter(LeaveRecord.status != "已銷假").count(),
            "monthly_scheduled": len(month_schedules), "monthly_completed": len(month_records),
            "monthly_estimated_revenue": sum((row.quantity or 1) * (row.service_item.price or 0) for row in month_schedules if row.service_item),
            "monthly_revenue": sum((row.quantity or 1) * (row.service_item.price or 0) for row in month_records if row.service_item),
        }
        return render_template(
            "analytics.html", title=title, view=view, stats=stats, cms=cms, roles=roles, months=months,
            client_statuses=client_statuses, employee_statuses=employee_statuses, districts=districts,
            service_usage=service_usage, employee_workload=employee_workload,
            analysis_metrics=analysis_metrics, analysis_granularity=analysis_granularity,
            analysis_start=analysis_start, analysis_end=analysis_end, analysis_updated=date.today(),
            employee_gender=employee_gender, case_gender=case_gender, employee_age=employee_age,
            employee_job_types=employee_job_types, case_age=case_age, disability_levels=disability_levels,
        )

    @app.get("/schedules.xlsx")
    @login_required
    def schedules_xlsx():
        return xlsx_response_from_csv_response(schedules_csv(), "schedules.xlsx")

    @app.get("/payroll.xlsx")
    @login_required
    def payroll_xlsx():
        year_month = request.args.get("year_month", date.today().strftime("%Y-%m"))
        return xlsx_response_from_csv_response(payroll_csv(), f"payroll-{year_month}.xlsx")

    @app.get("/visit-records.xlsx")
    @login_required
    def visit_records_xlsx():
        return xlsx_response_from_csv_response(visit_records_csv(), "visit-records.xlsx")

    @app.get("/forms.xlsx")
    @login_required
    def forms_xlsx():
        return xlsx_response_from_csv_response(forms_csv(), "form-overview.xlsx")

    @app.get("/attendance.xlsx")
    @login_required
    def attendance_xlsx():
        return xlsx_response_from_csv_response(attendance_csv(), "attendance.xlsx")

    @app.get("/calendar.xlsx")
    @login_required
    def calendar_xlsx():
        return xlsx_response_from_csv_response(calendar_csv(), "calendar.xlsx")

    @app.get("/health/<record_type>.xlsx")
    @login_required
    def health_xlsx(record_type: str):
        return xlsx_response_from_csv_response(health_csv(record_type), f"health-{record_type}.xlsx")

    @app.get("/reports/<kind>.xlsx")
    @login_required
    def report_xlsx(kind: str):
        return xlsx_response_from_csv_response(report_csv(kind), f"{kind}.xlsx")

    @app.get("/reports/jobs/<int:item_id>.xlsx")
    @login_required
    def report_job_xlsx(item_id: int):
        job = db.get_or_404(ReportJob, item_id)
        if job.report_type in REPORTS and not REPORTS[job.report_type][0].__name__.endswith("_zip_bytes"):
            return report_job_download_zip(item_id)
        csv_result = report_job_download(item_id)
        if not isinstance(csv_result, Response):
            return csv_result
        return xlsx_response_from_csv_response(csv_result, f"{job.year_month.replace('-', '年')}月_{job.report_type}.xlsx")

    @app.route("/modules/<slug>")
    @login_required
    def module_page(slug: str):
        targets: dict[str, tuple[str, dict[str, object]]] = {
            "calendar": ("calendar_events", {"section": "personal"}),
            "location": ("location_manager", {}),
            "visit-records": ("visit_records", {}),
            "tocc": ("health_records", {"record_type": "covid"}),
            "form-reminders": ("form_reminders", {}),
            "form-overview": ("form_overview", {}),
            "contracts": ("contracts", {}),
            "attendance": ("attendance", {"section": "records"}),
            "holiday-calendar": ("parameters", {"section": "holidays"}),
            "interviews": ("interviews", {}),
            "evaluation": ("evaluations", {"section": "overview"}),
            "custom-settings": ("parameters", {"section": "service-time"}),
            "enterprise-overview": ("analytics", {"view": "enterprise-overview"}),
            "employee-overview": ("analytics", {"view": "employee-overview"}),
            "case-overview": ("analytics", {"view": "case-overview"}),
            "operation-trends": ("analytics", {"view": "operation-trends"}),
            "operation-analysis": ("analytics", {"view": "operation-analysis"}),
        }
        target = targets.get(slug)
        if not target:
            abort(404)
        endpoint, values = target
        return redirect(url_for(endpoint, **values))


app = create_app()


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        seed_data()
    app.run()
