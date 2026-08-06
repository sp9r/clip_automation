import os
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from fontTools.ttLib.tables._n_a_m_e import NameRecord

def instantiate_font(vf_path, output_path, wght_value):
    print(f"Loading {vf_path}...")
    font = TTFont(vf_path)
    
    # バリアブルフォントの軸情報を取得
    if 'fvar' not in font:
        print("Not a variable font.")
        return
        
    axes = {a.axisTag: a for a in font['fvar'].axes}
    print("Axes:", list(axes.keys()))
    
    # Instantiate
    print(f"Instantiating with wght={wght_value}...")
    # inplaceでフォントインスタンスを作る
    instantiateVariableFont(font, {"wght": wght_value}, inplace=True, overlap=False)
    
    # Family Name などを書き換える (GDI等での検索を確実にするため)
    new_family = f"Noto Sans JP Custom_{wght_value}"
    
    name_table = font['name']
    for record in name_table.names:
        # nameID 1 (Font Family name)
        # nameID 4 (Full font name)
        # nameID 6 (PostScript name)
        if record.nameID in (1, 4, 6):
            old_name = record.toUnicode()
            new_name = old_name.replace("Noto Sans JP", new_family)
            if record.nameID == 1:
                new_name = new_family
            record.string = new_name.encode('utf-16-be') if record.isUnicode() else new_name.encode('mac-roman', 'ignore')

    print(f"Saving to {output_path}...")
    font.save(output_path)
    print("Done.")

if __name__ == "__main__":
    vf_path = os.path.expanduser("~\\AppData\\Local\\Microsoft\\Windows\\Fonts\\NotoSans-VariableFont_wdth,wght.ttf")
    # 代わりにシステムのNatoSansJP VFがあるか？
    vf_jp_path = "C:\\Windows\\Fonts\\NotoSansJP-VF.ttf"
    if os.path.exists(vf_jp_path):
        instantiate_font(vf_jp_path, "test_custom_extrabold.ttf", 800)
    else:
        print(f"Cannot find {vf_jp_path}")
