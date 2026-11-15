import json
from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime, Date, Time,
    Text, ForeignKey
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class Role(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), unique=True, nullable=False)
    description = Column(String(255), nullable=True)
    is_system = Column(Boolean, default=False)
    permissions_json = Column(Text, default="{}")

    users = relationship("User", back_populates="role")

    @property
    def permissions(self):
        try:
            return json.loads(self.permissions_json or "{}")
        except Exception:
            return {}

    @permissions.setter
    def permissions(self, val):
        self.permissions_json = json.dumps(val or {})


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(80), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(150), nullable=False)
    email = Column(String(150), nullable=True)
    phone = Column(String(50), nullable=True)
    cpf = Column(String(20), nullable=True)
    role_id = Column(Integer, ForeignKey("roles.id"), nullable=True)
    active = Column(Boolean, default=True)
    approval_status = Column(String(30), default="APPROVED")  # PENDING, APPROVED, REJECTED
    approval_notes = Column(Text, nullable=True)
    requested_role = Column(String(80), nullable=True)
    must_change_password = Column(Boolean, default=False)
    failed_attempts = Column(Integer, default=0)
    locked_until = Column(DateTime, nullable=True)
    last_login = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.now)

    role = relationship("Role", back_populates="users")
    employee = relationship("Employee", back_populates="user", uselist=False)
    reset_codes = relationship("PasswordResetCode", back_populates="user", cascade="all, delete-orphan")

    def has_permission(self, permission_key: str) -> bool:
        if not self.active:
            return False
        if self.role and self.role.name == "Administrador":
            return True
        if self.role:
            return bool(self.role.permissions.get(permission_key, False))
        return False


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    username = Column(String(80), nullable=True)
    action = Column(String(100), nullable=False)
    details = Column(Text, nullable=True)
    timestamp = Column(DateTime, default=datetime.now)


class Employee(Base):
    __tablename__ = "employees"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    name = Column(String(150), nullable=False)
    cpf = Column(String(20), nullable=True)
    phone = Column(String(50), nullable=True)
    email = Column(String(150), nullable=True)
    address = Column(String(255), nullable=True)
    birth_date = Column(Date, nullable=True)
    hire_date = Column(Date, nullable=True)
    role_name = Column(String(80), nullable=False, default="Tatuador")
    specialty = Column(String(150), nullable=True)
    default_commission_rate = Column(Float, default=50.0)  # Percentage, e.g. 50%
    salary = Column(Float, default=0.0)
    active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.now)

    user = relationship("User", back_populates="employee")
    appointments = relationship("Appointment", back_populates="employee")
    services = relationship("ServiceRecord", back_populates="employee")


class Client(Base):
    __tablename__ = "clients"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(150), nullable=False)
    cpf = Column(String(20), nullable=True)
    birth_date = Column(Date, nullable=True)
    phone = Column(String(50), nullable=True)
    whatsapp = Column(String(50), nullable=True)
    email = Column(String(150), nullable=True)
    address = Column(String(255), nullable=True)
    allergies_health_info = Column(Text, nullable=True)  # Declared health information (LGPD sensitive)
    emergency_contact = Column(String(150), nullable=True)
    photo_path = Column(String(500), nullable=True)  # Photo storage relative path
    notes = Column(Text, nullable=True)
    active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.now)

    appointments = relationship("Appointment", back_populates="client")
    services = relationship("ServiceRecord", back_populates="client")
    documents = relationship("ConsentDocument", back_populates="client")


class ServiceCatalog(Base):
    __tablename__ = "service_catalog"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(150), nullable=False)
    category = Column(String(80), nullable=False)  # Tatuagem, Piercing, Troca de joia, Manutenção, Retoque, Outros
    description = Column(Text, nullable=True)
    default_price = Column(Float, default=0.0)
    estimated_duration_min = Column(Integer, default=60)
    default_commission_rate = Column(Float, default=50.0)
    enabled_roles = Column(String(150), default="Tatuador,Piercer")
    active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.now)


class Material(Base):
    __tablename__ = "materials"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(150), nullable=False)
    internal_code = Column(String(50), unique=True, nullable=True)
    category = Column(String(80), nullable=False)  # Agulhas, Cartuchos, Tintas, Luvas, Máscaras, Produtos de higienização, Materiais descartáveis, Equipamentos, Outros
    brand = Column(String(100), nullable=True)
    supplier = Column(String(150), nullable=True)
    quantity = Column(Float, default=0.0)
    unit = Column(String(20), default="un")  # un, ml, cx, pacote, par
    cost_price = Column(Float, default=0.0)
    min_stock = Column(Float, default=5.0)
    expiration_date = Column(Date, nullable=True)
    lot_number = Column(String(80), nullable=True)
    location = Column(String(100), nullable=True)
    notes = Column(Text, nullable=True)
    active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.now)

    movements = relationship("MaterialMovement", back_populates="material")


class MaterialMovement(Base):
    __tablename__ = "material_movements"

    id = Column(Integer, primary_key=True, autoincrement=True)
    material_id = Column(Integer, ForeignKey("materials.id"), nullable=False)
    type = Column(String(30), nullable=False)  # ENTRADA, SAIDA, AJUSTE, CONSUMO_SERVICO
    quantity = Column(Float, nullable=False)
    reason = Column(String(255), nullable=True)
    unit_cost = Column(Float, default=0.0)
    date = Column(DateTime, default=datetime.now)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    service_record_id = Column(Integer, ForeignKey("service_records.id"), nullable=True)

    material = relationship("Material", back_populates="movements")


class Jewelry(Base):
    __tablename__ = "jewelries"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(150), nullable=False)
    sku = Column(String(50), unique=True, nullable=True)
    category = Column(String(80), nullable=False)  # Labret, Argola, Barbell, Nostril, Septum, Microdermal, Clicker, Outros
    material_type = Column(String(80), nullable=True)  # Titânio G23, Titânio ASTM F136, Aço Cirúrgico 316L, Ouro 14k/18k, Bioplast
    brand = Column(String(100), nullable=True)
    model = Column(String(100), nullable=True)
    color = Column(String(50), nullable=True)
    thickness_gauge = Column(String(30), nullable=True)  # e.g. 1.2mm / 16G, 1.6mm / 14G
    length_diameter = Column(String(30), nullable=True)  # e.g. 8mm, 10mm, 6mm
    thread_type = Column(String(50), nullable=True)  # Rosca Interna, Rosca Externa, Sem Rosca (Push-fit)
    supplier = Column(String(150), nullable=True)
    quantity = Column(Integer, default=0)
    cost_price = Column(Float, default=0.0)
    sale_price = Column(Float, default=0.0)
    min_stock = Column(Integer, default=3)
    lot_number = Column(String(80), nullable=True)
    photo_path = Column(String(500), nullable=True)  # Photo storage relative path
    notes = Column(Text, nullable=True)
    active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.now)

    movements = relationship("JewelryMovement", back_populates="jewelry")


class JewelryMovement(Base):
    __tablename__ = "jewelry_movements"

    id = Column(Integer, primary_key=True, autoincrement=True)
    jewelry_id = Column(Integer, ForeignKey("jewelries.id"), nullable=False)
    type = Column(String(30), nullable=False)  # ENTRADA, SAIDA, VENDA_DIRETA, CONSUMO_PROCEDIMENTO, AJUSTE
    quantity = Column(Integer, nullable=False)
    unit_price = Column(Float, default=0.0)
    date = Column(DateTime, default=datetime.now)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    service_record_id = Column(Integer, ForeignKey("service_records.id"), nullable=True)
    notes = Column(String(255), nullable=True)

    jewelry = relationship("Jewelry", back_populates="movements")


class Appointment(Base):
    __tablename__ = "appointments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    client_id = Column(Integer, ForeignKey("clients.id"), nullable=False)
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=False)
    service_id = Column(Integer, ForeignKey("service_catalog.id"), nullable=True)
    scheduled_date = Column(Date, nullable=False)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    status = Column(String(30), default="AGENDADO")  # AGENDADO, CONFIRMADO, CONCLUIDO, CANCELADO, NAO_COMPARECEU
    deposit_amount = Column(Float, default=0.0)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.now)

    client = relationship("Client", back_populates="appointments")
    employee = relationship("Employee", back_populates="appointments")
    service_catalog = relationship("ServiceCatalog")


class ServiceRecord(Base):
    __tablename__ = "service_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    client_id = Column(Integer, ForeignKey("clients.id"), nullable=False)
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=False)
    service_catalog_id = Column(Integer, ForeignKey("service_catalog.id"), nullable=True)
    appointment_id = Column(Integer, ForeignKey("appointments.id"), nullable=True)
    date = Column(DateTime, default=datetime.now)
    service_type = Column(String(80), nullable=False)  # Tatuagem, Piercing, Troca de joia, Manutenção, Retoque, Outro
    description = Column(Text, nullable=False)
    charged_value = Column(Float, default=0.0)
    payment_method = Column(String(50), default="Pix")  # Dinheiro, Pix, Cartão de Crédito, Cartão de Débito, Transferência, Outro
    employee_commission_rate = Column(Float, default=50.0)
    employee_commission_value = Column(Float, default=0.0)
    studio_net_value = Column(Float, default=0.0)
    observations = Column(Text, nullable=True)
    commission_paid = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.now)

    client = relationship("Client", back_populates="services")
    employee = relationship("Employee", back_populates="services")
    materials_used = relationship("ServiceMaterialUsed", back_populates="service_record", cascade="all, delete-orphan")
    jewelries_used = relationship("ServiceJewelryUsed", back_populates="service_record", cascade="all, delete-orphan")
    photos = relationship("ServicePhoto", back_populates="service_record", cascade="all, delete-orphan")
    documents = relationship("ConsentDocument", back_populates="service_record")


class ServiceMaterialUsed(Base):
    __tablename__ = "service_materials_used"

    id = Column(Integer, primary_key=True, autoincrement=True)
    service_record_id = Column(Integer, ForeignKey("service_records.id"), nullable=False)
    material_id = Column(Integer, ForeignKey("materials.id"), nullable=False)
    quantity = Column(Float, nullable=False)

    service_record = relationship("ServiceRecord", back_populates="materials_used")
    material = relationship("Material")


class ServiceJewelryUsed(Base):
    __tablename__ = "service_jewelries_used"

    id = Column(Integer, primary_key=True, autoincrement=True)
    service_record_id = Column(Integer, ForeignKey("service_records.id"), nullable=False)
    jewelry_id = Column(Integer, ForeignKey("jewelries.id"), nullable=False)
    quantity = Column(Integer, default=1)
    charged_price = Column(Float, default=0.0)

    service_record = relationship("ServiceRecord", back_populates="jewelries_used")
    jewelry = relationship("Jewelry")


class ServicePhoto(Base):
    __tablename__ = "service_photos"

    id = Column(Integer, primary_key=True, autoincrement=True)
    service_record_id = Column(Integer, ForeignKey("service_records.id"), nullable=True)
    client_id = Column(Integer, ForeignKey("clients.id"), nullable=False)
    file_path = Column(String(500), nullable=False)
    description = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.now)

    service_record = relationship("ServiceRecord", back_populates="photos")


class ConsentDocument(Base):
    __tablename__ = "consent_documents"

    id = Column(Integer, primary_key=True, autoincrement=True)
    client_id = Column(Integer, ForeignKey("clients.id"), nullable=False)
    service_record_id = Column(Integer, ForeignKey("service_records.id"), nullable=True)
    title = Column(String(150), nullable=False)
    content_text = Column(Text, nullable=False)
    is_minor = Column(Boolean, default=False)
    guardian_name = Column(String(150), nullable=True)
    guardian_cpf = Column(String(20), nullable=True)
    image_authorized = Column(Boolean, default=True)
    signed_date = Column(DateTime, default=datetime.now)
    signature_file_path = Column(String(500), nullable=True)
    attached_file_path = Column(String(500), nullable=True)
    created_at = Column(DateTime, default=datetime.now)

    client = relationship("Client", back_populates="documents")
    service_record = relationship("ServiceRecord", back_populates="documents")


class FinancialTransaction(Base):
    __tablename__ = "financial_transactions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    type = Column(String(20), nullable=False)  # RECEITA, DESPESA
    category = Column(String(100), nullable=False)
    # RECEITA: Serviços de tatuagem, Serviços de piercing, Venda de joias, Outros recebimentos
    # DESPESA: Compra de materiais, Compra de joias, Aluguel, Água, Energia, Internet, Marketing, Salários, Comissões, Manutenção, Outras despesas
    description = Column(String(255), nullable=False)
    amount = Column(Float, nullable=False)
    due_date = Column(Date, nullable=False)
    payment_date = Column(Date, nullable=True)
    payment_method = Column(String(50), nullable=True)  # Dinheiro, Pix, Cartão de Crédito, Cartão de Débito, Transferência, Outro
    status = Column(String(20), default="PAGO")  # PAGO, PENDENTE, ATRASADO
    installment_current = Column(Integer, default=1)
    installment_total = Column(Integer, default=1)
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=True)
    client_id = Column(Integer, ForeignKey("clients.id"), nullable=True)
    service_record_id = Column(Integer, ForeignKey("service_records.id"), nullable=True)
    jewelry_movement_id = Column(Integer, ForeignKey("jewelry_movements.id"), nullable=True)
    created_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.now)

    employee = relationship("Employee")
    client = relationship("Client")
    service_record = relationship("ServiceRecord")


class CommissionPayment(Base):
    __tablename__ = "commission_payments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=False)
    period_start = Column(Date, nullable=False)
    period_end = Column(Date, nullable=False)
    total_amount = Column(Float, nullable=False)
    payment_date = Column(Date, default=datetime.now)
    payment_method = Column(String(50), default="Pix")
    financial_transaction_id = Column(Integer, ForeignKey("financial_transactions.id"), nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.now)

    employee = relationship("Employee")


class SystemSetting(Base):
    __tablename__ = "system_settings"

    key = Column(String(100), primary_key=True)
    value = Column(Text, nullable=True)


class PasswordResetCode(Base):
    __tablename__ = "password_reset_codes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    email = Column(String(150), nullable=False)
    code_hash = Column(String(255), nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used = Column(Boolean, default=False)
    attempts = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.now)

    user = relationship("User", back_populates="reset_codes")


class MobileDevice(Base):
    __tablename__ = "mobile_devices"

    id = Column(Integer, primary_key=True, autoincrement=True)
    device_uuid = Column(String(100), unique=True, nullable=False, index=True)
    device_name = Column(String(150), nullable=False)
    pairing_token_hash = Column(String(255), nullable=False)
    last_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    ip_address = Column(String(50), nullable=True)
    app_version = Column(String(30), default="2.0.0")
    status = Column(String(30), default="AUTORIZADO")  # PENDENTE, AUTORIZADO, BLOQUEADO, REVOGADO
    paired_at = Column(DateTime, default=datetime.now)
    last_seen_at = Column(DateTime, default=datetime.now)

    last_user = relationship("User")


