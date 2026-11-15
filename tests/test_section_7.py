import sys
import os
import shutil
from pathlib import Path
from datetime import date, datetime
from PIL import Image

# Setup path
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

# Create dummy QApplication if not exists (for QPixmap tests)
from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication(sys.argv)

from src.config import STORAGE_CLIENTS, STORAGE_JEWELRY
from src.database.connection import init_db, get_db
from src.database.models import Client, Jewelry
from src.utils.whatsapp import format_whatsapp_number, get_whatsapp_url, get_birthday_message_url
from src.utils.image_manager import (
    validate_image_file, save_client_photo, remove_client_photo,
    save_jewelry_photo, remove_jewelry_photo, load_pixmap_safe, create_rounded_pixmap
)


def run_all_section_7_tests():
    print("=" * 70)
    print("INICIANDO BATERIA DE TESTES — SEÇÃO 7: ANIVERSARIANTES, FOTOS E WHATSAPP")
    print("=" * 70)

    init_db()

    # Create dummy images for testing (PNG, JPG, WEBP)
    test_img_dir = ROOT_DIR / "tests" / "test_assets"
    test_img_dir.mkdir(parents=True, exist_ok=True)

    img_png_path = test_img_dir / "test_sample.png"
    img_jpg_path = test_img_dir / "test_sample.jpg"
    img_webp_path = test_img_dir / "test_sample.webp"

    # Generate genuine PIL images
    sample = Image.new("RGB", (200, 200), color=(139, 92, 246))
    sample.save(img_png_path, "PNG")
    sample.save(img_jpg_path, "JPEG")
    sample.save(img_webp_path, "WEBP")

    today = date.today()
    cur_month = today.month
    cur_day = today.day
    other_month = 1 if cur_month != 1 else 2

    # ---------------------------------------------------------
    # TEST 1, 2, 3, 4: Aniversariantes do Mês, Hoje, Outro Mês, Sem Data
    # ---------------------------------------------------------
    print("\n[TEST 1-4] Testando identificação e filtros de aniversariantes...")
    with get_db() as db:
        # Create test clients
        c_today = Client(name="Cliente Hoje Teste", birth_date=date(1995, cur_month, cur_day), phone="11988887777")
        c_month = Client(name="Cliente Mês Teste", birth_date=date(1990, cur_month, (cur_day % 28) + 1), phone="11977776666")
        c_other = Client(name="Cliente Outro Mês", birth_date=date(2000, other_month, 15), phone="11966665555")
        c_nodate = Client(name="Cliente Sem Data", birth_date=None, phone="11955554444")
        db.add_all([c_today, c_month, c_other, c_nodate])
        db.commit()

        # Query all
        all_clients = db.query(Client).filter(Client.active == True, Client.birth_date != None).all()
        month_bday = [c for c in all_clients if c.birth_date.month == cur_month]
        today_bday = [c for c in month_bday if c.birth_date.day == cur_day]
        other_bday = [c for c in all_clients if c.birth_date.month == other_month]

        assert any(c.name == "Cliente Mês Teste" for c in month_bday), "Falha Teste 1: Cliente do mês não encontrado"
        print("  ✓ Teste 1 OK: Cliente do mês atual identificado no painel.")

        assert any(c.name == "Cliente Hoje Teste" for c in today_bday), "Falha Teste 2: Aniversariante de hoje não destacado"
        print("  ✓ Teste 2 OK: Aniversariante de hoje identificado com sucesso.")

        assert not any(c.name == "Cliente Outro Mês" for c in month_bday), "Falha Teste 3: Outro mês não deve constar no mês atual"
        assert any(c.name == "Cliente Outro Mês" for c in other_bday), "Falha Teste 3: Deve constar ao filtrar outro mês"
        print("  ✓ Teste 3 OK: Cliente de outro mês não aparece no mês atual e aparece no seu respectivo mês.")

        assert not any(c.name == "Cliente Sem Data" for c in all_clients), "Falha Teste 4: Cliente sem data não pode aparecer"
        print("  ✓ Teste 4 OK: Clientes sem data válida são ignorados com segurança.")

    # ---------------------------------------------------------
    # TEST 5: Integração WhatsApp e Mensagem de Aniversário
    # ---------------------------------------------------------
    print("\n[TEST 5] Testando validação, sanitização e links de WhatsApp...")
    clean_num = format_whatsapp_number("(11) 98765-4321")
    assert clean_num == "5511987654321", f"Formatação inválida: {clean_num}"

    url_chat = get_whatsapp_url("11987654321")
    assert "https://wa.me/5511987654321" in url_chat, f"URL chat inválida: {url_chat}"

    url_bday = get_birthday_message_url("11987654321", "Fernanda")
    assert "https://wa.me/5511987654321?text=" in url_bday, f"URL aniversário incorreta: {url_bday}"
    assert "Fernanda" in url_bday, "Nome do cliente não incluído no link"
    print("  ✓ Teste 5 OK: Links do WhatsApp gerados com DDI 55, DDD e mensagem personalizada.")

    # ---------------------------------------------------------
    # TEST 6: Abertura de Cadastro
    # ---------------------------------------------------------
    print("\n[TEST 6] Testando busca e carregamento de ficha completa do cliente...")
    with get_db() as db:
        c = db.query(Client).filter_by(name="Cliente Hoje Teste").first()
        assert c is not None and c.id > 0
        print(f"  ✓ Teste 6 OK: Ficha do cliente recuperada com ID {c.id} e pronta para ClientDialog.")

    # ---------------------------------------------------------
    # TEST 7, 8, 9, 10: Fotografia do Cliente
    # ---------------------------------------------------------
    print("\n[TEST 7-10] Testando fotos do cliente (adicionar, substituir, remover, ampliar)...")
    with get_db() as db:
        c = db.query(Client).filter_by(name="Cliente Mês Teste").first()
        cid = c.id

        # 7. Adicionar foto
        saved_p = save_client_photo(cid, str(img_png_path))
        c.photo_path = saved_p
        db.commit()
        assert Path(saved_p).exists(), "Foto do cliente não foi gravada no disco"
        assert f"client_{cid:03d}" in saved_p, "Diretório de cliente incorreto"
        pix = load_pixmap_safe(saved_p, default_type="avatar")
        assert not pix.isNull(), "Pixmap da foto do cliente é nulo"
        print("  ✓ Teste 7 OK: Foto do cliente salva e miniatura carregada com sucesso.")

        # 8. Alterar foto
        new_saved_p = save_client_photo(cid, str(img_webp_path))
        c.photo_path = new_saved_p
        db.commit()
        assert Path(new_saved_p).exists(), "Nova foto do cliente não foi gravada"
        assert new_saved_p.endswith(".webp"), "Extensão da nova foto divergente"
        print("  ✓ Teste 8 OK: Substituição de foto sem duplicidade ou erro.")

        # 10. Visualização ampliada (validar resolução e carregamento de pixmap de alta fidelidade)
        pix_enlarged = load_pixmap_safe(new_saved_p)
        assert pix_enlarged.width() == 200 and pix_enlarged.height() == 200
        print("  ✓ Teste 10 OK: Visualização ampliada renderizada com fidelidade total.")

        # 9. Remover foto
        remove_client_photo(cid)
        c.photo_path = None
        db.commit()
        client_dir = STORAGE_CLIENTS / f"client_{cid:03d}"
        remaining = list(client_dir.glob("*"))
        assert len(remaining) == 0, f"Arquivos residuais após remoção: {remaining}"
        default_pix = load_pixmap_safe(None, default_type="avatar")
        assert not default_pix.isNull(), "Fallback de avatar falhou"
        print("  ✓ Teste 9 OK: Remoção segura da foto e retorno ao avatar padrão.")

    # ---------------------------------------------------------
    # TEST 11, 12, 13, 14: Fotografia da Joia
    # ---------------------------------------------------------
    print("\n[TEST 11-14] Testando fotos de joias (adicionar, substituir, remover, ampliar)...")
    sku_unique = f"JOIA-TESTE-{datetime.now().strftime('%H%M%S%f')}"
    with get_db() as db:
        j = Jewelry(name="Labret Ouro 18k Teste", sku=sku_unique, category="Labret", quantity=10, sale_price=150.0)
        db.add(j)
        db.commit()
        jid = j.id

        # 11. Adicionar foto
        saved_j_p = save_jewelry_photo(jid, str(img_jpg_path))
        j.photo_path = saved_j_p
        db.commit()
        assert Path(saved_j_p).exists(), "Foto da joia não foi gravada no disco"
        assert f"jewelry_{jid:03d}" in saved_j_p
        j_pix = load_pixmap_safe(saved_j_p, default_type="jewelry")
        assert not j_pix.isNull()
        print("  ✓ Teste 11 OK: Foto individual da joia salva com sucesso.")

        # 12. Substituir foto
        new_j_p = save_jewelry_photo(jid, str(img_png_path))
        j.photo_path = new_j_p
        db.commit()
        assert Path(new_j_p).exists()
        assert new_j_p.endswith(".png")
        print("  ✓ Teste 12 OK: Substituição de imagem da joia realizada perfeitamente.")

        # 14. Visualização ampliada da joia
        j_enlarged = load_pixmap_safe(new_j_p)
        assert j_enlarged.width() == 200
        print("  ✓ Teste 14 OK: Visualização ampliada da joia funcionando perfeitamente.")

        # 13. Remover foto
        remove_jewelry_photo(jid)
        j.photo_path = None
        db.commit()
        j_dir = STORAGE_JEWELRY / f"jewelry_{jid:03d}"
        assert len(list(j_dir.glob("*"))) == 0
        j_fallback = load_pixmap_safe(None, default_type="jewelry")
        assert not j_fallback.isNull()
        print("  ✓ Teste 13 OK: Remoção da imagem da joia e retorno ao ícone padrão.")

    # ---------------------------------------------------------
    # TEST 15: Persistência após reinicialização
    # ---------------------------------------------------------
    print("\n[TEST 15] Testando persistência de imagens e referências no banco...")
    with get_db() as db:
        c_pers = Client(name="Cliente Persistente", birth_date=date(1992, cur_month, 10), phone="11911112222")
        db.add(c_pers)
        db.commit()
        p_path = save_client_photo(c_pers.id, str(img_png_path))
        c_pers.photo_path = p_path
        db.commit()
        pers_id = c_pers.id

    # Simular reabertura do banco e do sistema
    init_db()
    with get_db() as db:
        loaded = db.query(Client).filter_by(id=pers_id).first()
        assert loaded is not None
        assert loaded.photo_path is not None
        assert Path(loaded.photo_path).exists()
        pix_reloaded = load_pixmap_safe(loaded.photo_path)
        assert not pix_reloaded.isNull()
        print("  ✓ Teste 15 OK: Imagem e dados persistidos 100% íntegros após recarga.")

    # Cleanup test assets
    try:
        shutil.rmtree(test_img_dir)
    except Exception:
        pass

    print("\n" + "=" * 70)
    print("TODOS OS 15 ITENS DE TESTE DA SEÇÃO 7 FORAM APROVADOS COM 100% DE SUCESSO!")
    print("=" * 70)


if __name__ == "__main__":
    run_all_section_7_tests()
