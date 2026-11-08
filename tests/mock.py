import argparse
import json
import os
import sys
from collections import Counter
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


UNITS = [
    ("pieces", "Штуки", "шт", "Количество комплектующих или элементов"),
    ("watt", "Ватты", "Вт", "Мощность или рассеиваемое тепло"),
    ("gigahertz", "Гигагерцы", "ГГц", "Тактовая частота"),
    ("gigabyte", "Гигабайты", "ГБ", "Объём памяти или накопителя"),
    ("megahertz", "Мегагерцы", "МГц", "Частота памяти"),
    ("millimeter", "Миллиметры", "мм", "Габариты комплектующих"),
    ("megabyte_second", "Мегабайты в секунду", "МБ/с", "Скорость чтения или записи"),
    ("gram", "Граммы", "г", "Масса термоинтерфейса или комплекта"),
    ("gigabit_second", "Гигабиты в секунду", "Гбит/с", "Скорость сетевого подключения"),
    ("cubic_feet_minute", "Кубические футы в минуту", "CFM", "Воздушный поток вентилятора"),
    ("decibel", "Децибелы", "дБА", "Уровень шума вентилятора"),
    ("watt_meter_kelvin", "Ватты на метр-кельвин", "Вт/(м·К)", "Теплопроводность"),
    ("rack_unit", "Юниты rack-шкафа", "U", "Высота серверного оборудования"),
    ("hour", "Часы", "ч", "Трудозатраты на сборку, настройку и тестирование"),
]

ENUMERATIONS = [
    ("vendors", "Производители комплектующих", [
        "AMD", "Intel", "NVIDIA", "ASUS", "MSI", "Gigabyte", "ASRock", "Supermicro",
        "Kingston", "Corsair", "G.Skill", "Crucial", "Samsung", "Western Digital",
        "Seagate", "Seasonic", "be quiet!", "Cooler Master", "SilverStone",
        "Fractal Design", "Lian Li", "NZXT", "Noctua", "Deepcool", "Arctic",
        "Thermal Grizzly", "Gelid", "StarTech.com", "Cable Matters", "UGREEN",
        "TP-Link", "Broadcom", "HighPoint", "Icy Dock", "Dynatron",
    ]),
    ("cpu_sockets", "Сокеты процессоров", [
        "AM4", "AM5", "LGA1700", "LGA1851", "LGA4677", "SP5",
    ]),
    ("memory_types", "Типы памяти", ["DDR4", "DDR5", "GDDR6", "GDDR6X", "GDDR7"]),
    ("interfaces", "Интерфейсы комплектующих", [
        "PCIe 2.0 x4", "PCIe 3.0 x4", "PCIe 3.0 x8", "PCIe 3.0 x16",
        "PCIe 4.0 x4", "PCIe 4.0 x8", "PCIe 4.0 x16", "PCIe 5.0 x4",
        "PCIe 5.0 x16", "SATA III", "SAS 12 Гбит/с",
    ]),
    ("form_factors", "Форм-факторы комплектующих", [
        "ATX", "Micro-ATX", "Mini-ITX", "E-ATX", "SFX", "SFX-L", "1U", "2U",
    ]),
    ("server_form_factors", "Серверные форм-факторы", ["SSI EEB", "SSI CEB"]),
    ("efficiency", "Сертификаты эффективности БП", [
        "80 PLUS Bronze", "80 PLUS Gold", "80 PLUS Platinum", "80 PLUS Titanium",
    ]),
    ("storage_form_factors", "Форм-факторы накопителей", [
        "M.2 2280", "2.5 дюйма", "3.5 дюйма", "U.2",
    ]),
    ("cooling_types", "Типы охлаждения", ["Воздушное", "Необслуживаемая СЖО"]),
    ("memory_ecc", "Поддержка коррекции ошибок памяти", [
        "Non-ECC", "ECC Unbuffered", "ECC Registered",
    ]),
    ("psu_designs", "Исполнение блока питания", ["Одиночный БП", "Резервируемый БП"]),
    ("fan_connectors", "Разъёмы вентиляторов", ["4-pin PWM", "3-pin DC"]),
    ("thermal_types", "Типы термоинтерфейсов", ["Термопаста", "Термопрокладка"]),
    ("cable_types", "Типы и разъёмы кабелей", [
        "SATA — SATA", "SATA угловой — SATA", "SFF-8643 — 4×SATA",
        "RJ45 Cat6 — RJ45 Cat6", "RJ45 Cat6A — RJ45 Cat6A",
        "12VHPWR — 12VHPWR", "EPS 8-pin — EPS 8-pin",
        "PCIe x16 — PCIe x16 (райзер)",
    ]),
    ("mounting_types", "Типы крепежа и переходников", [
        "Набор винтов M3 и 6-32", "Стойки материнской платы",
        "Переходник 2.5 в 3.5 дюйма", "Салазки hot-swap 3.5 дюйма",
        "Крепление кулера AM4/AM5",
    ]),
    ("network_connectors", "Разъёмы сетевых адаптеров", [
        "SFP+", "SFP28", "RJ45 1GbE", "RJ45 2.5GbE", "RJ45 10GbE",
    ]),
    ("controller_types", "Типы дисковых контроллеров", ["RAID-контроллер", "HBA-контроллер"]),
    ("backplane_types", "Типы серверных объединительных плат", [
        "SAS/SATA диски", "SAS/SATA и NVMe диски",
    ]),
    ("rack_accessory_types", "Типы принадлежностей для rack-шкафа", [
        "Направляющие 2U/3U", "Направляющие 4U", "Кабельный органайзер 1U",
        "Крепёжные гайки и винты M6",
    ]),
]

PARAMETERS = [
    {"code": "vendor", "name": "Производитель", "type": "enum", "enum": "vendors"},
    {"code": "release_date", "name": "Дата выхода", "type": "datetime"},
    {"code": "socket", "name": "Процессорный сокет", "type": "enum", "enum": "cpu_sockets"},
    {"code": "cores", "name": "Количество ядер", "type": "integer", "unit": "pieces", "min": 1, "max": 128},
    {"code": "threads", "name": "Количество потоков", "type": "integer", "unit": "pieces", "min": 1, "max": 256},
    {"code": "base_frequency", "name": "Базовая частота", "type": "real", "unit": "gigahertz", "min": "0.5", "max": "8"},
    {"code": "tdp", "name": "TDP", "type": "integer", "unit": "watt", "min": 1, "max": 600},
    {"code": "gpu_memory", "name": "Объём видеопамяти", "type": "integer", "unit": "gigabyte", "min": 1, "max": 128},
    {"code": "memory_type", "name": "Тип памяти", "type": "enum", "enum": "memory_types"},
    {"code": "interface", "name": "Интерфейс", "type": "enum", "enum": "interfaces"},
    {"code": "length", "name": "Длина видеокарты", "type": "integer", "unit": "millimeter", "min": 100, "max": 500},
    {"code": "memory_slots", "name": "Слоты памяти", "type": "integer", "unit": "pieces", "min": 1, "max": 16},
    {"code": "capacity", "name": "Объём", "type": "integer", "unit": "gigabyte", "min": 1, "max": 32768},
    {"code": "frequency", "name": "Частота памяти", "type": "integer", "unit": "megahertz", "min": 800, "max": 10000},
    {"code": "modules", "name": "Модулей в комплекте", "type": "integer", "unit": "pieces", "min": 1, "max": 8},
    {"code": "read_speed", "name": "Скорость чтения", "type": "integer", "unit": "megabyte_second", "min": 1, "max": 20000},
    {"code": "write_speed", "name": "Скорость записи", "type": "integer", "unit": "megabyte_second", "min": 1, "max": 20000},
    {"code": "rpm", "name": "Скорость вращения", "type": "integer", "min": 1, "max": 20000},
    {"code": "power", "name": "Номинальная мощность", "type": "integer", "unit": "watt", "min": 100, "max": 3000},
    {"code": "efficiency", "name": "Сертификат эффективности", "type": "enum", "enum": "efficiency"},
    {"code": "form_factor", "name": "Форм-фактор", "type": "enum", "enum": "form_factors"},
    {"code": "storage_form_factor", "name": "Форм-фактор накопителя", "type": "enum", "enum": "storage_form_factors"},
    {"code": "max_gpu_length", "name": "Максимальная длина видеокарты", "type": "integer", "unit": "millimeter", "min": 150, "max": 600},
    {"code": "cooling_type", "name": "Тип охлаждения", "type": "enum", "enum": "cooling_types"},
    {"code": "height", "name": "Высота кулера", "type": "integer", "unit": "millimeter", "min": 20, "max": 250},
    {"code": "radiator_size", "name": "Размер радиатора", "type": "integer", "unit": "millimeter", "min": 120, "max": 480},
    {"code": "ecc_type", "name": "Коррекция ошибок памяти", "type": "enum", "enum": "memory_ecc"},
    {"code": "psu_design", "name": "Исполнение блока питания", "type": "enum", "enum": "psu_designs"},
    {"code": "rack_units", "name": "Высота в rack-шкафу", "type": "integer", "unit": "rack_unit", "min": 1, "max": 12},
    {"code": "drive_bays", "name": "Количество дисковых отсеков", "type": "integer", "unit": "pieces", "min": 1, "max": 48},
    {"code": "fan_size", "name": "Размер вентилятора", "type": "integer", "unit": "millimeter", "min": 40, "max": 200},
    {"code": "airflow", "name": "Воздушный поток", "type": "real", "unit": "cubic_feet_minute", "min": "1", "max": "300"},
    {"code": "noise_level", "name": "Уровень шума", "type": "real", "unit": "decibel", "min": "0", "max": "80"},
    {"code": "fan_connector", "name": "Разъём вентилятора", "type": "enum", "enum": "fan_connectors"},
    {"code": "thermal_type", "name": "Тип термоинтерфейса", "type": "enum", "enum": "thermal_types"},
    {"code": "thermal_conductivity", "name": "Теплопроводность", "type": "real", "unit": "watt_meter_kelvin", "min": "0.1", "max": "100"},
    {"code": "weight", "name": "Масса", "type": "real", "unit": "gram", "min": "0.1", "max": "1000"},
    {"code": "pad_thickness", "name": "Толщина термопрокладки", "type": "real", "unit": "millimeter", "min": "0.1", "max": "10"},
    {"code": "cable_type", "name": "Тип кабеля", "type": "enum", "enum": "cable_types"},
    {"code": "cable_length", "name": "Длина кабеля", "type": "integer", "unit": "millimeter", "min": 50, "max": 30000},
    {"code": "mounting_type", "name": "Тип крепежа", "type": "enum", "enum": "mounting_types"},
    {"code": "network_speed", "name": "Скорость порта", "type": "integer", "unit": "gigabit_second", "min": 1, "max": 400},
    {"code": "network_connector", "name": "Сетевой разъём", "type": "enum", "enum": "network_connectors"},
    {"code": "ports", "name": "Количество портов", "type": "integer", "unit": "pieces", "min": 1, "max": 64},
    {"code": "controller_type", "name": "Тип контроллера", "type": "enum", "enum": "controller_types"},
    {"code": "raid_levels", "name": "Поддерживаемые уровни RAID", "type": "string"},
    {"code": "backplane_type", "name": "Поддерживаемые накопители", "type": "enum", "enum": "backplane_types"},
    {"code": "rack_accessory_type", "name": "Тип принадлежности", "type": "enum", "enum": "rack_accessory_types"},
]


def product(name: str, price: str, quantity: int, description: str, active: bool = True, **values: Any):
    return {
        "name": name,
        "price": price,
        "quantity": quantity,
        "description": description,
        "active": active,
        "values": values,
    }


CATEGORIES = [
    {
        "code": "CPU", "name": "Процессоры",
        "parameters": ["vendor", "socket", "cores", "threads", "base_frequency", "tdp", "release_date"],
        "required": ["vendor", "socket", "cores", "threads", "base_frequency", "tdp"],
        "products": [
            product("AMD Ryzen 5 7600", "22990.00", 14, "Шестиядерный процессор Zen 4 для AM5", vendor="AMD", socket="AM5", cores=6, threads=12, base_frequency="3.8", tdp=65, release_date="2023-01-10T00:00:00"),
            product("AMD Ryzen 7 7800X3D", "45990.00", 7, "Игровой процессор с 3D V-Cache", vendor="AMD", socket="AM5", cores=8, threads=16, base_frequency="4.2", tdp=120, release_date="2023-04-06T00:00:00"),
            product("AMD Ryzen 9 7950X", "59990.00", 4, "Шестнадцатиядерный процессор для рабочих задач", vendor="AMD", socket="AM5", cores=16, threads=32, base_frequency="4.5", tdp=170, release_date="2022-09-27T00:00:00"),
            product("AMD Ryzen 5 5600", "11990.00", 18, "Доступный процессор для платформы AM4", vendor="AMD", socket="AM4", cores=6, threads=12, base_frequency="3.5", tdp=65, release_date="2022-04-04T00:00:00"),
            product("Intel Core i5-14600K", "31990.00", 9, "Процессор Raptor Lake Refresh с разблокированным множителем", vendor="Intel", socket="LGA1700", cores=14, threads=20, base_frequency="3.5", tdp=125, release_date="2023-10-17T00:00:00"),
            product("Intel Core i7-14700K", "43990.00", 6, "Двадцатиядерный процессор для игр и создания контента", vendor="Intel", socket="LGA1700", cores=20, threads=28, base_frequency="3.4", tdp=125, release_date="2023-10-17T00:00:00"),
            product("Intel Core Ultra 7 265K", "49990.00", 3, "Процессор Arrow Lake для новой платформы Intel", vendor="Intel", socket="LGA1851", cores=20, threads=20, base_frequency="3.9", tdp=125, release_date="2024-10-24T00:00:00", active=False),
            product("AMD EPYC 9354", "389990.00", 2, "Серверный процессор Genoa с 32 ядрами", vendor="AMD", socket="SP5", cores=32, threads=64, base_frequency="3.25", tdp=280, release_date="2022-11-10T00:00:00"),
            product("AMD EPYC 9554", "699990.00", 2, "Серверный процессор Genoa с 64 ядрами", vendor="AMD", socket="SP5", cores=64, threads=128, base_frequency="3.1", tdp=360, release_date="2022-11-10T00:00:00"),
            product("Intel Xeon Gold 5418Y", "329990.00", 3, "Процессор Sapphire Rapids для двухсокетных серверов", vendor="Intel", socket="LGA4677", cores=24, threads=48, base_frequency="2.0", tdp=185, release_date="2023-01-10T00:00:00"),
        ],
    },
    {
        "code": "GPU", "name": "Видеокарты",
        "parameters": ["vendor", "gpu_memory", "memory_type", "interface", "length", "tdp", "release_date"],
        "required": ["vendor", "gpu_memory", "memory_type", "interface", "length", "tdp"],
        "products": [
            product("NVIDIA GeForce RTX 4060", "36990.00", 12, "Компактная видеокарта для Full HD", vendor="NVIDIA", gpu_memory=8, memory_type="GDDR6", interface="PCIe 4.0 x16", length=240, tdp=115, release_date="2023-06-29T00:00:00"),
            product("NVIDIA GeForce RTX 4070 SUPER", "74990.00", 8, "Видеокарта Ada Lovelace для 1440p", vendor="NVIDIA", gpu_memory=12, memory_type="GDDR6X", interface="PCIe 4.0 x16", length=280, tdp=220, release_date="2024-01-17T00:00:00"),
            product("NVIDIA GeForce RTX 4080 SUPER", "119990.00", 3, "Видеокарта для 4K и трассировки лучей", vendor="NVIDIA", gpu_memory=16, memory_type="GDDR6X", interface="PCIe 4.0 x16", length=310, tdp=320, release_date="2024-01-31T00:00:00"),
            product("NVIDIA GeForce RTX 5090", "299990.00", 1, "Флагманская видеокарта Blackwell", vendor="NVIDIA", gpu_memory=32, memory_type="GDDR7", interface="PCIe 5.0 x16", length=340, tdp=575, release_date="2025-01-30T00:00:00", active=False),
            product("AMD Radeon RX 7600", "31990.00", 10, "Видеокарта RDNA 3 начального уровня", vendor="AMD", gpu_memory=8, memory_type="GDDR6", interface="PCIe 4.0 x16", length=245, tdp=165, release_date="2023-05-25T00:00:00"),
            product("AMD Radeon RX 7800 XT", "59990.00", 7, "Видеокарта с 16 ГБ памяти для 1440p", vendor="AMD", gpu_memory=16, memory_type="GDDR6", interface="PCIe 4.0 x16", length=287, tdp=263, release_date="2023-09-06T00:00:00"),
            product("AMD Radeon RX 7900 XTX", "99990.00", 4, "Флагманская видеокарта RDNA 3", vendor="AMD", gpu_memory=24, memory_type="GDDR6", interface="PCIe 4.0 x16", length=320, tdp=355, release_date="2022-12-13T00:00:00"),
            product("NVIDIA RTX A4000", "89990.00", 2, "Профессиональный однослотовый графический адаптер", vendor="NVIDIA", gpu_memory=16, memory_type="GDDR6", interface="PCIe 4.0 x16", length=241, tdp=140, release_date="2021-04-12T00:00:00"),
        ],
    },
    {
        "code": "MB", "name": "Материнские платы",
        "parameters": ["vendor", "socket", "form_factor", "memory_type", "memory_slots", "release_date"],
        "required": ["vendor", "socket", "form_factor", "memory_type", "memory_slots"],
        "products": [
            product("ASUS ROG STRIX B650E-F GAMING WIFI", "24990.00", 8, "Плата AM5 с PCIe 5.0 и Wi-Fi", vendor="ASUS", socket="AM5", form_factor="ATX", memory_type="DDR5", memory_slots=4, release_date="2022-10-10T00:00:00"),
            product("ASRock B650M Pro RS", "15990.00", 11, "Компактная плата для процессоров Ryzen", vendor="ASRock", socket="AM5", form_factor="Micro-ATX", memory_type="DDR5", memory_slots=4, release_date="2023-02-01T00:00:00"),
            product("MSI MAG B760 TOMAHAWK WIFI", "21990.00", 6, "Плата LGA1700 с сильной подсистемой питания", vendor="MSI", socket="LGA1700", form_factor="ATX", memory_type="DDR5", memory_slots=4, release_date="2023-01-03T00:00:00"),
            product("Gigabyte Z790 AORUS ELITE AX", "27990.00", 5, "Плата на Z790 с четырьмя слотами DDR5", vendor="Gigabyte", socket="LGA1700", form_factor="ATX", memory_type="DDR5", memory_slots=4, release_date="2022-10-20T00:00:00"),
            product("ASUS ROG MAXIMUS Z890 HERO", "69990.00", 2, "Плата для Intel Core Ultra с расширенным охлаждением", vendor="ASUS", socket="LGA1851", form_factor="ATX", memory_type="DDR5", memory_slots=4, release_date="2024-10-24T00:00:00"),
            product("Supermicro X13SEI-F", "64990.00", 2, "Серверная плата для Intel Xeon Scalable", vendor="Supermicro", socket="LGA4677", form_factor="SSI EEB", memory_type="DDR5", memory_slots=8, release_date="2023-01-10T00:00:00"),
            product("MSI B550M PRO-VDH WIFI", "9990.00", 10, "Плата AM4 для доступной сборки на DDR4", vendor="MSI", socket="AM4", form_factor="Micro-ATX", memory_type="DDR4", memory_slots=4, release_date="2020-06-01T00:00:00"),
            product("ASRock B650E PG-ITX WiFi", "29990.00", 4, "Плата Mini-ITX для компактной системы AM5", vendor="ASRock", socket="AM5", form_factor="Mini-ITX", memory_type="DDR5", memory_slots=2, release_date="2022-11-01T00:00:00"),
            product("Supermicro H13SSL-N", "74990.00", 3, "Односокетная серверная плата AMD EPYC SP5", vendor="Supermicro", socket="SP5", form_factor="ATX", memory_type="DDR5", memory_slots=8, release_date="2022-11-10T00:00:00"),
        ],
    },
    {
        "code": "RAM", "name": "Оперативная память",
        "parameters": ["vendor", "memory_type", "capacity", "frequency", "modules", "ecc_type", "release_date"],
        "required": ["vendor", "memory_type", "capacity", "frequency", "modules"],
        "products": [
            product("Kingston FURY Beast DDR5 32 ГБ", "10990.00", 20, "Комплект из двух модулей DDR5-5600", vendor="Kingston", memory_type="DDR5", capacity=32, frequency=5600, modules=2, release_date="2022-01-01T00:00:00"),
            product("Corsair Vengeance DDR5 64 ГБ", "21990.00", 9, "Комплект 2×32 ГБ с частотой 6000 МГц", vendor="Corsair", memory_type="DDR5", capacity=64, frequency=6000, modules=2, release_date="2022-06-01T00:00:00"),
            product("G.Skill Trident Z5 RGB DDR5 32 ГБ", "16990.00", 8, "Высокочастотный комплект DDR5-6400", vendor="G.Skill", memory_type="DDR5", capacity=32, frequency=6400, modules=2, release_date="2023-01-01T00:00:00"),
            product("Crucial DDR4 16 ГБ", "5490.00", 25, "Два базовых модуля DDR4-3200", vendor="Crucial", memory_type="DDR4", capacity=16, frequency=3200, modules=2, release_date="2020-06-01T00:00:00"),
            product("Kingston FURY Renegade DDR4 32 ГБ", "8990.00", 13, "Комплект DDR4-3600 для платформы AM4", vendor="Kingston", memory_type="DDR4", capacity=32, frequency=3600, modules=2, release_date="2021-03-01T00:00:00"),
            product("Samsung ECC DDR5 64 ГБ", "24990.00", 4, "Серверный комплект памяти с коррекцией ошибок", vendor="Samsung", memory_type="DDR5", capacity=64, frequency=4800, modules=2, ecc_type="ECC Registered", release_date="2022-11-01T00:00:00"),
            product("Samsung DDR5 RDIMM 128 ГБ", "49990.00", 4, "Комплект регистровой ECC-памяти для EPYC и Xeon", vendor="Samsung", memory_type="DDR5", capacity=128, frequency=4800, modules=2, ecc_type="ECC Registered", release_date="2022-11-01T00:00:00"),
            product("Kingston Server Premier DDR5 ECC 32 ГБ", "15990.00", 8, "Комплект ECC Unbuffered для сервера начального уровня", vendor="Kingston", memory_type="DDR5", capacity=32, frequency=4800, modules=2, ecc_type="ECC Unbuffered", release_date="2022-11-01T00:00:00"),
        ],
    },
    {
        "code": "SSD", "name": "SSD-накопители",
        "parameters": ["vendor", "capacity", "interface", "read_speed", "write_speed", "storage_form_factor", "release_date"],
        "required": ["vendor", "capacity", "interface", "read_speed", "write_speed", "storage_form_factor"],
        "products": [
            product("Samsung 990 PRO 1 ТБ", "11990.00", 16, "NVMe SSD для системы и игр", vendor="Samsung", capacity=1024, interface="PCIe 4.0 x4", read_speed=7450, write_speed=6900, storage_form_factor="M.2 2280", release_date="2022-10-01T00:00:00"),
            product("Samsung 990 PRO 2 ТБ", "19990.00", 10, "Ёмкий NVMe SSD с высокой скоростью записи", vendor="Samsung", capacity=2048, interface="PCIe 4.0 x4", read_speed=7450, write_speed=6900, storage_form_factor="M.2 2280", release_date="2022-10-01T00:00:00"),
            product("WD Black SN850X 1 ТБ", "10990.00", 12, "Игровой SSD с контроллером PCIe 4.0", vendor="Western Digital", capacity=1024, interface="PCIe 4.0 x4", read_speed=7300, write_speed=6300, storage_form_factor="M.2 2280", release_date="2022-07-01T00:00:00"),
            product("Kingston KC3000 2 ТБ", "16990.00", 7, "Производительный накопитель для рабочей станции", vendor="Kingston", capacity=2048, interface="PCIe 4.0 x4", read_speed=7000, write_speed=7000, storage_form_factor="M.2 2280", release_date="2021-11-01T00:00:00"),
            product("Crucial T700 2 ТБ", "29990.00", 3, "SSD PCIe 5.0 с максимальной скоростью чтения", vendor="Crucial", capacity=2048, interface="PCIe 5.0 x4", read_speed=12400, write_speed=11800, storage_form_factor="M.2 2280", release_date="2023-05-30T00:00:00"),
            product("Samsung 870 EVO 1 ТБ", "8990.00", 14, "SATA SSD для модернизации старого компьютера", vendor="Samsung", capacity=1024, interface="SATA III", read_speed=560, write_speed=530, storage_form_factor="2.5 дюйма", release_date="2020-12-01T00:00:00"),
            product("Samsung PM9A3 1,92 ТБ U.2", "29990.00", 5, "Корпоративный NVMe SSD для серверной корзины", vendor="Samsung", capacity=1920, interface="PCIe 4.0 x4", read_speed=6800, write_speed=5000, storage_form_factor="U.2", release_date="2021-04-01T00:00:00"),
        ],
    },
    {
        "code": "HDD", "name": "Жёсткие диски",
        "parameters": ["vendor", "capacity", "interface", "storage_form_factor", "rpm", "release_date"],
        "required": ["vendor", "capacity", "interface", "storage_form_factor", "rpm"],
        "products": [
            product("WD Blue 1 ТБ", "5990.00", 15, "Накопитель для домашнего компьютера", vendor="Western Digital", capacity=1024, interface="SATA III", storage_form_factor="3.5 дюйма", rpm=7200, release_date="2020-01-01T00:00:00"),
            product("Seagate BarraCuda 2 ТБ", "7490.00", 13, "Универсальный HDD для документов и игр", vendor="Seagate", capacity=2048, interface="SATA III", storage_form_factor="3.5 дюйма", rpm=7200, release_date="2020-01-01T00:00:00"),
            product("WD Red Plus 4 ТБ", "13990.00", 8, "Диск для домашнего или офисного NAS", vendor="Western Digital", capacity=4096, interface="SATA III", storage_form_factor="3.5 дюйма", rpm=5400, release_date="2021-01-01T00:00:00"),
            product("Seagate Exos X18 18 ТБ", "39990.00", 3, "Корпоративный диск большой ёмкости", vendor="Seagate", capacity=18432, interface="SATA III", storage_form_factor="3.5 дюйма", rpm=7200, release_date="2020-09-01T00:00:00"),
            product("Seagate Exos X20 20 ТБ SAS", "49990.00", 3, "SAS-диск для серверного RAID-контроллера", vendor="Seagate", capacity=20480, interface="SAS 12 Гбит/с", storage_form_factor="3.5 дюйма", rpm=7200, release_date="2021-06-01T00:00:00"),
        ],
    },
    {
        "code": "PSU", "name": "Блоки питания",
        "parameters": ["vendor", "power", "efficiency", "form_factor", "psu_design", "release_date"],
        "required": ["vendor", "power", "efficiency", "form_factor"],
        "products": [
            product("Corsair RM750e", "9990.00", 12, "Модульный блок питания для игровой сборки", vendor="Corsair", power=750, efficiency="80 PLUS Gold", form_factor="ATX", release_date="2023-02-01T00:00:00"),
            product("Corsair RM850x", "14990.00", 8, "Модульный БП с тихим вентилятором", vendor="Corsair", power=850, efficiency="80 PLUS Gold", form_factor="ATX", release_date="2021-06-01T00:00:00"),
            product("Seasonic Focus GX-1000", "19990.00", 4, "Киловаттный источник питания для мощной видеокарты", vendor="Seasonic", power=1000, efficiency="80 PLUS Gold", form_factor="ATX", release_date="2020-01-01T00:00:00"),
            product("be quiet! Dark Power 13 1000W", "29990.00", 3, "Блок питания с сертификатом Titanium", vendor="be quiet!", power=1000, efficiency="80 PLUS Titanium", form_factor="ATX", release_date="2023-01-24T00:00:00"),
            product("Cooler Master MWE 650 Bronze", "6490.00", 17, "Доступный БП для офисной или игровой системы", vendor="Cooler Master", power=650, efficiency="80 PLUS Bronze", form_factor="ATX", release_date="2020-01-01T00:00:00"),
            product("SilverStone SX650-G", "12990.00", 5, "Компактный блок питания формата SFX", vendor="SilverStone", power=650, efficiency="80 PLUS Gold", form_factor="SFX", release_date="2019-06-01T00:00:00"),
            product("Supermicro PWS-920P-SQ", "24990.00", 4, "Резервируемый модуль питания для серверного шасси", vendor="Supermicro", power=920, efficiency="80 PLUS Platinum", form_factor="1U", psu_design="Резервируемый БП", release_date="2020-01-01T00:00:00"),
            product("Supermicro PWS-2K20A-1R", "59990.00", 2, "Резервируемый БП для мощного вычислительного узла", vendor="Supermicro", power=2200, efficiency="80 PLUS Titanium", form_factor="1U", psu_design="Резервируемый БП", release_date="2022-01-01T00:00:00"),
        ],
    },
    {
        "code": "CASE", "name": "Корпуса",
        "parameters": ["vendor", "form_factor", "max_gpu_length", "rack_units", "drive_bays", "release_date"],
        "required": ["vendor", "form_factor", "max_gpu_length"],
        "products": [
            product("Fractal Design North", "14990.00", 6, "Корпус ATX с деревянными элементами", vendor="Fractal Design", form_factor="ATX", max_gpu_length=355, release_date="2022-12-07T00:00:00"),
            product("Lian Li Lancool 216", "11990.00", 7, "Корпус с двумя 160-мм вентиляторами", vendor="Lian Li", form_factor="E-ATX", max_gpu_length=392, release_date="2022-11-01T00:00:00"),
            product("NZXT H5 Flow", "9990.00", 10, "Корпус среднего размера с сетчатой передней панелью", vendor="NZXT", form_factor="ATX", max_gpu_length=365, release_date="2022-05-01T00:00:00"),
            product("Cooler Master NR200P", "10990.00", 4, "Корпус Mini-ITX для компактной сборки", vendor="Cooler Master", form_factor="Mini-ITX", max_gpu_length=330, release_date="2020-07-01T00:00:00"),
            product("be quiet! Pure Base 500DX", "11990.00", 8, "Корпус ATX с подсветкой и тремя вентиляторами", vendor="be quiet!", form_factor="ATX", max_gpu_length=369, release_date="2020-04-01T00:00:00"),
            product("Supermicro CSE-825TQ-R740LPB", "89990.00", 2, "Шасси 2U с восемью hot-swap отсеками", vendor="Supermicro", form_factor="SSI EEB", max_gpu_length=340, rack_units=2, drive_bays=8, release_date="2020-01-01T00:00:00"),
            product("Supermicro CSE-743TQ-1200B-SQ", "99990.00", 2, "Башенное или стоечное шасси 4U для сервера", vendor="Supermicro", form_factor="SSI EEB", max_gpu_length=340, rack_units=4, drive_bays=8, release_date="2020-01-01T00:00:00"),
            product("SilverStone RM41-506", "39990.00", 3, "Шасси 4U с шестью hot-swap отсеками", vendor="SilverStone", form_factor="SSI EEB", max_gpu_length=338, rack_units=4, drive_bays=6, release_date="2022-01-01T00:00:00"),
        ],
    },
    {
        "code": "COOLING", "name": "Охлаждение процессоров",
        "parameters": ["vendor", "cooling_type", "tdp", "height", "radiator_size", "socket", "release_date"],
        "required": ["vendor", "cooling_type", "tdp"],
        "products": [
            product("Noctua NH-D15", "12990.00", 5, "Двухбашенный воздушный кулер", vendor="Noctua", cooling_type="Воздушное", tdp=250, height=165, release_date="2014-04-01T00:00:00"),
            product("Deepcool AK400", "3990.00", 18, "Компактная башня с четырьмя тепловыми трубками", vendor="Deepcool", cooling_type="Воздушное", tdp=220, height=155, release_date="2022-01-01T00:00:00"),
            product("be quiet! Dark Rock 4", "8990.00", 7, "Тихий кулер для производительного процессора", vendor="be quiet!", cooling_type="Воздушное", tdp=200, height=163, release_date="2018-02-01T00:00:00"),
            product("Corsair iCUE H100i RGB ELITE", "13990.00", 6, "Необслуживаемая СЖО с радиатором 240 мм", vendor="Corsair", cooling_type="Необслуживаемая СЖО", tdp=300, radiator_size=240, release_date="2022-03-01T00:00:00"),
            product("Arctic Liquid Freezer III 360", "14990.00", 4, "СЖО с радиатором 360 мм и дополнительным вентилятором VRM", vendor="Arctic", cooling_type="Необслуживаемая СЖО", tdp=350, radiator_size=360, release_date="2024-01-01T00:00:00"),
            product("Noctua NH-U14S DX-4677", "15990.00", 3, "Воздушный кулер для Intel Xeon LGA4677", vendor="Noctua", cooling_type="Воздушное", tdp=350, height=165, socket="LGA4677", release_date="2023-01-10T00:00:00"),
            product("Dynatron A38", "8990.00", 5, "Активный кулер 2U для процессоров AMD EPYC SP5", vendor="Dynatron", cooling_type="Воздушное", tdp=400, height=67, socket="SP5", release_date="2022-11-10T00:00:00"),
        ],
    },
    {
        "code": "FAN", "name": "Корпусные вентиляторы",
        "parameters": ["vendor", "fan_size", "rpm", "airflow", "noise_level", "fan_connector"],
        "required": ["vendor", "fan_size", "rpm", "airflow", "noise_level", "fan_connector"],
        "products": [
            product("Noctua NF-A12x25 PWM", "3990.00", 12, "Тихий вентилятор 120 мм с рамкой Sterrox", vendor="Noctua", fan_size=120, rpm=2000, airflow="60.1", noise_level="22.6", fan_connector="4-pin PWM"),
            product("Arctic P12 PWM PST", "790.00", 25, "Вентилятор 120 мм с последовательным подключением", vendor="Arctic", fan_size=120, rpm=1800, airflow="56.3", noise_level="22.5", fan_connector="4-pin PWM"),
            product("be quiet! Silent Wings 4 140 мм", "2990.00", 10, "Малошумный вентилятор для корпуса или радиатора", vendor="be quiet!", fan_size=140, rpm=1100, airflow="51.3", noise_level="13.6", fan_connector="4-pin PWM"),
            product("Noctua NF-A4x20 PWM", "1990.00", 8, "Вентилятор 40 мм для компактного серверного шасси", vendor="Noctua", fan_size=40, rpm=5000, airflow="5.5", noise_level="14.9", fan_connector="4-pin PWM"),
            product("Arctic F8 PWM PST", "690.00", 20, "Вентилятор 80 мм для небольшого корпуса", vendor="Arctic", fan_size=80, rpm=2000, airflow="31.0", noise_level="22.5", fan_connector="4-pin PWM"),
        ],
    },
    {
        "code": "THERMAL", "name": "Термопаста и термопрокладки",
        "parameters": ["vendor", "thermal_type", "thermal_conductivity", "weight", "pad_thickness"],
        "required": ["vendor", "thermal_type", "thermal_conductivity"],
        "products": [
            product("Arctic MX-6 4 г", "990.00", 20, "Термопаста для процессора и видеочипа", vendor="Arctic", thermal_type="Термопаста", thermal_conductivity="12.5", weight="4"),
            product("Noctua NT-H2 3,5 г", "1290.00", 15, "Термопаста с салфетками для очистки", vendor="Noctua", thermal_type="Термопаста", thermal_conductivity="10.2", weight="3.5"),
            product("Thermal Grizzly Kryonaut 1 г", "1490.00", 12, "Термопаста для мощных процессоров", vendor="Thermal Grizzly", thermal_type="Термопаста", thermal_conductivity="14", weight="1"),
            product("Gelid GC-Extreme 3,5 г", "1190.00", 10, "Термопаста для CPU и GPU", vendor="Gelid", thermal_type="Термопаста", thermal_conductivity="8.5", weight="3.5"),
            product("Arctic TP-3 1 мм", "1290.00", 8, "Термопрокладка для VRM, памяти и SSD", vendor="Arctic", thermal_type="Термопрокладка", thermal_conductivity="6", pad_thickness="1"),
        ],
    },
    {
        "code": "CABLE", "name": "Кабели и райзеры",
        "parameters": ["vendor", "cable_type", "cable_length"],
        "required": ["vendor", "cable_type", "cable_length"],
        "products": [
            product("StarTech.com SATA III 50 см", "690.00", 30, "Прямой кабель данных для SATA SSD или HDD", vendor="StarTech.com", cable_type="SATA — SATA", cable_length=500),
            product("StarTech.com SATA III угловой 30 см", "590.00", 25, "Угловой SATA-кабель для плотной сборки", vendor="StarTech.com", cable_type="SATA угловой — SATA", cable_length=300),
            product("Cable Matters SFF-8643 — 4×SATA 50 см", "2990.00", 10, "Кабель SAS-контроллера на четыре SATA-накопителя", vendor="Cable Matters", cable_type="SFF-8643 — 4×SATA", cable_length=500),
            product("UGREEN Cat6 RJ45 2 м", "590.00", 35, "Патч-корд для гигабитной сети", vendor="UGREEN", cable_type="RJ45 Cat6 — RJ45 Cat6", cable_length=2000),
            product("StarTech.com Cat6A RJ45 5 м", "1490.00", 20, "Экранированный патч-корд для сети 10GbE", vendor="StarTech.com", cable_type="RJ45 Cat6A — RJ45 Cat6A", cable_length=5000),
            product("Corsair 12VHPWR 600W 60 см", "2990.00", 8, "Кабель питания современной видеокарты", vendor="Corsair", cable_type="12VHPWR — 12VHPWR", cable_length=600),
            product("Cable Matters EPS 8-pin 30 см", "1190.00", 12, "Удлинитель питания процессора", vendor="Cable Matters", cable_type="EPS 8-pin — EPS 8-pin", cable_length=300),
            product("SilverStone PCIe 4.0 x16 Riser 20 см", "6990.00", 5, "Райзер для вертикальной установки видеокарты", vendor="SilverStone", cable_type="PCIe x16 — PCIe x16 (райзер)", cable_length=200),
        ],
    },
    {
        "code": "MOUNT", "name": "Винты, стойки и крепления",
        "parameters": ["vendor", "mounting_type", "weight"],
        "required": ["vendor", "mounting_type"],
        "products": [
            product("StarTech.com PC Screw Kit 50 шт", "1490.00", 20, "Винты M3 и 6-32 для плат, дисков, БП и корпуса", vendor="StarTech.com", mounting_type="Набор винтов M3 и 6-32", weight="150"),
            product("SilverStone SST-CA03", "990.00", 15, "Стойки и винты для установки материнской платы", vendor="SilverStone", mounting_type="Стойки материнской платы", weight="100"),
            product("Icy Dock EZConvert MB882SP-1S-3B", "1290.00", 10, "Переходник SSD 2.5 дюйма в отсек 3.5 дюйма", vendor="Icy Dock", mounting_type="Переходник 2.5 в 3.5 дюйма", weight="90"),
            product("Supermicro MCP-220-00075-0B", "1990.00", 8, "Салазки hot-swap для накопителя 3.5 дюйма", vendor="Supermicro", mounting_type="Салазки hot-swap 3.5 дюйма", weight="120"),
            product("Noctua NM-AM4/AM5 Mounting Kit", "890.00", 10, "Крепление совместимого кулера на AM4 или AM5", vendor="Noctua", mounting_type="Крепление кулера AM4/AM5", weight="80"),
        ],
    },
    {
        "code": "NETWORK", "name": "Сетевые адаптеры",
        "parameters": ["vendor", "interface", "network_speed", "network_connector", "ports"],
        "required": ["vendor", "interface", "network_speed", "network_connector", "ports"],
        "products": [
            product("Intel X710-DA2", "24990.00", 5, "Двухпортовый серверный адаптер 10GbE SFP+", vendor="Intel", interface="PCIe 3.0 x8", network_speed=10, network_connector="SFP+", ports=2),
            product("NVIDIA ConnectX-4 Lx", "29990.00", 4, "Двухпортовый адаптер 25GbE SFP28", vendor="NVIDIA", interface="PCIe 3.0 x8", network_speed=25, network_connector="SFP28", ports=2),
            product("Intel I350-T4", "19990.00", 6, "Четырёхпортовый адаптер 1GbE для сервера", vendor="Intel", interface="PCIe 2.0 x4", network_speed=1, network_connector="RJ45 1GbE", ports=4),
            product("TP-Link TX201", "4990.00", 12, "Адаптер 2.5GbE для настольного ПК", vendor="TP-Link", interface="PCIe 2.0 x4", network_speed=2, network_connector="RJ45 2.5GbE", ports=1),
            product("ASUS XG-C100C", "9990.00", 8, "Адаптер 10GbE с разъёмом RJ45", vendor="ASUS", interface="PCIe 3.0 x4", network_speed=10, network_connector="RJ45 10GbE", ports=1),
        ],
    },
    {
        "code": "RAID", "name": "RAID- и HBA-контроллеры",
        "parameters": ["vendor", "interface", "controller_type", "ports", "raid_levels"],
        "required": ["vendor", "interface", "controller_type", "ports"],
        "products": [
            product("Broadcom MegaRAID 9560-8i", "79990.00", 3, "Восьмипортовый RAID-контроллер SAS/SATA/NVMe", vendor="Broadcom", interface="PCIe 4.0 x8", controller_type="RAID-контроллер", ports=8, raid_levels="0, 1, 5, 6, 10, 50, 60"),
            product("Broadcom MegaRAID 9460-16i", "59990.00", 4, "RAID-контроллер на 16 накопителей с кэшем", vendor="Broadcom", interface="PCIe 3.0 x8", controller_type="RAID-контроллер", ports=16, raid_levels="0, 1, 5, 6, 10, 50, 60"),
            product("Broadcom HBA 9300-8i", "29990.00", 6, "HBA для прямого подключения восьми SAS/SATA-дисков", vendor="Broadcom", interface="PCIe 3.0 x8", controller_type="HBA-контроллер", ports=8, raid_levels="JBOD"),
            product("HighPoint Rocket 750", "39990.00", 3, "HBA для большого SATA-массива или файлового сервера", vendor="HighPoint", interface="PCIe 2.0 x4", controller_type="HBA-контроллер", ports=40, raid_levels="JBOD"),
        ],
    },
    {
        "code": "BACKPLANE", "name": "Серверные объединительные платы",
        "parameters": ["vendor", "backplane_type", "ports"],
        "required": ["vendor", "backplane_type", "ports"],
        "products": [
            product("Supermicro BPN-SAS3-826A-N4", "29990.00", 3, "Backplane 2U на восемь SAS/SATA и четыре NVMe U.2", vendor="Supermicro", backplane_type="SAS/SATA и NVMe диски", ports=12),
            product("Supermicro BPN-SAS3-846A", "39990.00", 2, "Backplane на 24 SAS/SATA-накопителя для шасси 4U", vendor="Supermicro", backplane_type="SAS/SATA диски", ports=24),
            product("Icy Dock MB324SP-B", "12990.00", 4, "Отсек с объединительной платой для четырёх дисков 2.5 дюйма", vendor="Icy Dock", backplane_type="SAS/SATA диски", ports=4),
        ],
    },
    {
        "code": "RACK", "name": "Направляющие и принадлежности rack",
        "parameters": ["vendor", "rack_accessory_type", "rack_units"],
        "required": ["vendor", "rack_accessory_type", "rack_units"],
        "products": [
            product("Supermicro MCP-290-00053-0N", "9990.00", 5, "Направляющие для установки шасси 2U или 3U", vendor="Supermicro", rack_accessory_type="Направляющие 2U/3U", rack_units=2),
            product("Supermicro MCP-290-00115-0N", "11990.00", 4, "Направляющие для тяжёлого шасси 4U", vendor="Supermicro", rack_accessory_type="Направляющие 4U", rack_units=4),
            product("StarTech.com CMVELC1U", "3990.00", 8, "Горизонтальный кабельный органайзер для шкафа", vendor="StarTech.com", rack_accessory_type="Кабельный органайзер 1U", rack_units=1),
            product("StarTech.com M6 Cage Nut Kit 50 шт", "2490.00", 12, "Клеточные гайки и винты M6 для монтажа оборудования", vendor="StarTech.com", rack_accessory_type="Крепёжные гайки и винты M6", rack_units=1),
        ],
    },
]


class SeedError(RuntimeError):
    pass


class ApiClient:
    def __init__(self, base_url: str, username: str, password: str, timeout: float):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.token = ""
        self.username = username
        self.password = password

    def request(self, method: str, path: str, payload: dict[str, Any] | None = None) -> Any:
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        request = Request(
            f"{self.base_url}{path}",
            method=method,
            headers=headers,
            data=json.dumps(payload, ensure_ascii=False).encode() if payload is not None else None,
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                body = response.read()
        except HTTPError as error:
            body = error.read().decode(errors="replace")
            try:
                detail = json.loads(body).get("detail", body)
            except json.JSONDecodeError:
                detail = body
            raise SeedError(f"{method} {path}: HTTP {error.code}: {detail}") from error
        except URLError as error:
            raise SeedError(f"Не удалось подключиться к {self.base_url}: {error.reason}") from error
        return json.loads(body) if body else None

    def login(self) -> None:
        result = self.request("POST", "/auth/login", {
            "username": self.username,
            "password": self.password,
        })
        self.token = result["access_token"]


class DemoSeeder:
    def __init__(self, client: ApiClient):
        self.client = client
        self.created: Counter[str] = Counter()
        self.skipped: Counter[str] = Counter()
        self.units: dict[str, dict[str, Any]] = {}
        self.enumerations: dict[str, dict[str, Any]] = {}
        self.enum_values: dict[str, dict[str, Any]] = {}
        self.parameters = {item["code"]: item for item in PARAMETERS}
        self.categories: dict[str, dict[str, Any]] = {}
        self.products: dict[tuple[int, str], dict[str, Any]] = {}

    def run(self) -> None:
        root = self.client.request("GET", "/database/tree")
        if root.get("parent_id") is not None:
            raise SeedError("Маршрут /database/tree не вернул корневую категорию")
        self._load_existing()
        self._seed_units()
        self._seed_enumerations()
        self._seed_categories(root["id"])
        self._seed_parameters()
        self._seed_assignments()
        self._seed_products()
        info = self.client.request("GET", "/database/info")
        expected_products = sum(len(category["products"]) for category in CATEGORIES)
        print("\nНаполнение завершено.")
        print(f"Создано: {dict(self.created)}")
        print(f"Уже существовало: {dict(self.skipped)}")
        print(
            f"Каталог: {info['categories_count']} категорий с корнем, "
            f"{info['products_count']} изделий, "
            f"{info['parameter_values_count']} значений параметров. "
            f"Демонстрационный набор содержит {expected_products} изделий."
        )

    def _load_existing(self) -> None:
        for unit in self.client.request("GET", "/database/measurement-units"):
            self.units[f"existing:{unit['full_name'].casefold()}"] = unit
        for enumeration in self.client.request("GET", "/database/enumerations"):
            self.enumerations[f"existing:{enumeration['name'].casefold()}"] = enumeration
        for parameter in self.client.request("GET", "/database/parameters"):
            self.parameters[f"existing:{parameter['code'].casefold()}"] = parameter
        for category in self.client.request("GET", "/database/categories"):
            self.categories[f"existing:{category['code'].casefold()}"] = category
        offset = 0
        while True:
            page = self.client.request("POST", "/database/products/search", {
                "filters": [], "limit": 100, "offset": offset, "sort": "default",
            })
            for item in page["items"]:
                self.products[(item["category_id"], item["name"].casefold())] = item
            offset += len(page["items"])
            if offset >= page["total"] or not page["items"]:
                break

    def _seed_units(self) -> None:
        for key, full_name, short_name, description in UNITS:
            existing = self.units.get(f"existing:{full_name.casefold()}")
            if existing is not None:
                if existing["short_name"] != short_name:
                    raise SeedError(f"Единица «{full_name}» уже существует с другим сокращением")
                self.units[key] = existing
                self.skipped["units"] += 1
                continue
            unit = self.client.request("POST", "/database/measurement-units", {
                "full_name": full_name, "short_name": short_name, "description": description,
            })
            self.units[key] = unit
            self.created["units"] += 1
        print(f"Единицы измерения: {len(UNITS)}")

    def _seed_enumerations(self) -> None:
        for key, name, values in ENUMERATIONS:
            enumeration = self.enumerations.get(f"existing:{name.casefold()}")
            if enumeration is None:
                enumeration = self.client.request("POST", "/database/enumerations", {
                    "name": name, "description": "Справочник демонстрационного каталога",
                })
                self.created["enumerations"] += 1
            else:
                self.skipped["enumerations"] += 1
            self.enumerations[key] = enumeration
            existing_values = self.client.request(
                "GET", f"/database/enumerations/{enumeration['id']}/values"
            )
            values_by_name = {
                item["value"].casefold(): item
                for item in existing_values
                if item["item_type"] == "value" and item["value"] is not None
            }
            for priority, value in enumerate(values, start=1):
                enum_value = values_by_name.get(value.casefold())
                if enum_value is None:
                    enum_value = self.client.request(
                        "POST", f"/database/enumerations/{enumeration['id']}/values", {
                            "item_type": "value", "value": value, "child_enum_id": None,
                            "priority": priority * 10, "description": None,
                        },
                    )
                    self.created["enumeration_values"] += 1
                else:
                    self.skipped["enumeration_values"] += 1
                if value.casefold() in self.enum_values:
                    raise SeedError(f"Неоднозначное значение перечисления «{value}»")
                self.enum_values[value.casefold()] = enum_value

        parent = self.enumerations["form_factors"]
        child = self.enumerations["server_form_factors"]
        parent_values = self.client.request(
            "GET", f"/database/enumerations/{parent['id']}/values"
        )
        if any(
            item["item_type"] == "enum" and item["child_enum_id"] == child["id"]
            for item in parent_values
        ):
            self.skipped["nested_enumerations"] += 1
        else:
            self.client.request("POST", f"/database/enumerations/{parent['id']}/values", {
                "item_type": "enum", "value": None, "child_enum_id": child["id"],
                "priority": 100, "description": "Серверные размеры плат",
            })
            self.created["nested_enumerations"] += 1
        print(f"Перечисления: {len(ENUMERATIONS)}, включая вложенное серверное")

    def _seed_categories(self, root_id: int) -> None:
        for position, definition in enumerate(CATEGORIES, start=1):
            existing = self.categories.get(f"existing:{definition['code'].casefold()}")
            if existing is not None:
                if existing["name"] != definition["name"]:
                    raise SeedError(
                        f"Категория {definition['code']} уже существует с именем «{existing['name']}»"
                    )
                category = existing
                self.skipped["categories"] += 1
            else:
                category = self.client.request("POST", "/database/categories", {
                    "name": definition["name"], "code": definition["code"],
                    "parent_id": root_id, "sort_order": position * 10,
                    "quantity_unit_id": self.units["pieces"]["id"],
                })
                self.created["categories"] += 1
            self.categories[definition["code"]] = category
        print(f"Категории: {len(CATEGORIES)}")

    def _seed_parameters(self) -> None:
        for definition in PARAMETERS:
            code = definition["code"]
            parameter = self.parameters.get(f"existing:{code.casefold()}")
            expected_unit_id = self.units[definition["unit"]]["id"] if "unit" in definition else None
            expected_enum_id = self.enumerations[definition["enum"]]["id"] if "enum" in definition else None
            if parameter is not None:
                actual = (
                    parameter["parameter_type"], parameter["unit_id"], parameter["enum_id"],
                )
                expected = (definition["type"], expected_unit_id, expected_enum_id)
                if actual != expected:
                    raise SeedError(
                        f"Параметр «{code}» существует с несовместимой конфигурацией: "
                        f"ожидалось {expected}, получено {actual}"
                    )
                self.parameters[code] = {**definition, **parameter}
                self.skipped["parameters"] += 1
                continue
            parameter = self.client.request("POST", "/database/parameters", {
                "code": code, "name": definition["name"],
                "description": definition.get("description"),
                "parameter_type": definition["type"],
                "unit_id": expected_unit_id, "enum_id": expected_enum_id,
            })
            self.parameters[code] = {**definition, **parameter}
            self.created["parameters"] += 1
        print(f"Параметры: {len(PARAMETERS)}")

    def _seed_assignments(self) -> None:
        for category_definition in CATEGORIES:
            category = self.categories[category_definition["code"]]
            assignments = self.client.request(
                "GET", f"/database/categories/{category['id']}/parameters"
            )
            assigned = {item["parameter_id"] for item in assignments}
            required = set(category_definition["required"])
            for position, code in enumerate(category_definition["parameters"], start=1):
                parameter = self.parameters[code]
                if parameter["id"] in assigned:
                    self.skipped["category_parameters"] += 1
                    continue
                definition = self.parameters[code]
                self.client.request("POST", f"/database/categories/{category['id']}/parameters", {
                    "parameter_id": parameter["id"], "priority": position * 10,
                    "is_required": code in required,
                    "min_value": definition.get("min"), "max_value": definition.get("max"),
                })
                self.created["category_parameters"] += 1
        print("Назначения параметров готовы")

    def _seed_products(self) -> None:
        for category_definition in CATEGORIES:
            category = self.categories[category_definition["code"]]
            for definition in category_definition["products"]:
                key = (category["id"], definition["name"].casefold())
                if key in self.products:
                    self.skipped["products"] += 1
                    continue
                parameter_values = []
                for code, value in definition["values"].items():
                    parameter = self.parameters[code]
                    item = {"parameter_id": parameter["id"]}
                    if parameter["type"] == "enum":
                        enum_value = self.enum_values.get(str(value).casefold())
                        if enum_value is None:
                            raise SeedError(f"Не найдено значение «{value}» для параметра «{code}»")
                        item["enum_value_id"] = enum_value["id"]
                    elif parameter["type"] == "integer":
                        item["val_int"] = int(value)
                    elif parameter["type"] == "real":
                        item["val_real"] = str(value)
                    elif parameter["type"] == "datetime":
                        item["val_datetime"] = value
                    else:
                        item["val_str"] = str(value)
                    parameter_values.append(item)
                created = self.client.request("POST", "/database/products", {
                    "category_id": category["id"], "name": definition["name"],
                    "price": definition["price"], "quantity": definition["quantity"],
                    "description": definition["description"],
                    "parameter_values": parameter_values,
                })
                self.products[key] = created
                self.created["products"] += 1
                if definition["active"]:
                    self.client.request("PATCH", f"/database/products/{created['id']}/status", {
                        "status": "active",
                    })
                    self.created["activations"] += 1
            print(f"{category_definition['name']}: {len(category_definition['products'])} изделий")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Наполнить каталог МиСПрИС демонстрационными данными через HTTP API",
    )
    parser.add_argument(
        "--base-url",
        default=os.getenv("DEMO_SEED_BASE_URL", "http://127.0.0.1:8000"),
        help="Адрес приложения без /database (по умолчанию %(default)s или DEMO_SEED_BASE_URL)",
    )
    parser.add_argument(
        "--username", default=os.getenv("ADMIN_USERNAME", "admin"),
        help="Логин администратора (по умолчанию ADMIN_USERNAME)",
    )
    parser.add_argument(
        "--password", default=os.getenv("ADMIN_PASSWORD", "admin"),
        help="Пароль администратора (по умолчанию ADMIN_PASSWORD)",
    )
    parser.add_argument("--timeout", type=float, default=30.0, help="Таймаут HTTP-запроса в секундах")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.timeout <= 0:
        raise SeedError("Таймаут должен быть положительным")
    client = ApiClient(args.base_url, args.username, args.password, args.timeout)
    print(f"Подключение к {client.base_url}")
    client.login()
    print("Вход администратора выполнен. Существующие записи не перезаписываются.")
    DemoSeeder(client).run()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SeedError as error:
        print(f"Ошибка наполнения: {error}", file=sys.stderr)
        raise SystemExit(1) from error
