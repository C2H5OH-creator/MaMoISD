from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest

from src.tests.test_bom_tree import make_item, make_version
from src.tests.test_bom_versions import approve


def condition(parameter,value,operator='eq'):
    return dict(parameter=parameter,operator=operator,value=value)


def build_configuration_fixture(client,headers,category_id,tag=''):
    units=client.get('/database/measurement-units').json()
    unit=next((unit for unit in units if unit['short_name']=='шт'),None)
    if unit is None:
        response=client.post('/database/measurement-units',headers=headers,json={'full_name':'Штуки','short_name':'шт'})
        assert response.status_code==201,response.text
        unit=response.json()
    products,versions={},{}
    for key,name,price in [('ram16','Модуль 16 ГБ','100'),('ram32','Модуль 32 ГБ','180'),
        ('cpu_am5','CPU AM5','1000'),('cpu_lga','CPU LGA1700','1100'),('board_am5','Плата AM5','500'),
        ('board_lga','Плата LGA1700','600'),('fan','Вентилятор','50'),('setup','Настройка','20')]:
        response=client.post('/database/products',headers=headers,json=dict(name=name+tag,category_id=category_id,price=price,
            quantity=0,description=None,product_kind='service' if key=='setup' else 'component'))
        assert response.status_code==201,response.text
        products[key]=response.json()
        versions[key]=approve(client,headers,make_version(client,headers,products[key]['id']))
    for key,name,children in [('memory','Узел памяти',['ram16','ram32']),('pc','Типовой ПК',['memory','cpu_am5','cpu_lga','board_am5','board_lga','fan','setup'])]:
        response=client.post('/database/products',headers=headers,json=dict(name=name+tag,category_id=category_id,price='9999',quantity=0,description=None,product_kind='assembly'))
        assert response.status_code==201,response.text
        products[key]=response.json()
        versions[key]=approve(client,headers,make_version(client,headers,products[key]['id'],[make_item(versions[child],unit,position=i) for i,child in enumerate(children)]))
    tree=client.get(f"/database/products/{products['pc']['id']}/bom").json()
    positions={key:next(item['id'] for item in tree if item['component_version_id']==version['id']) for key,version in versions.items() if key!='pc'}
    rules=[]
    for key,parameter,value in [('ram16','ram_gb',['32']),('ram32','ram_gb','64'),('cpu_am5','cpu_socket','AM5'),
        ('cpu_lga','cpu_socket','LGA1700'),('board_am5','board_socket','AM5'),('board_lga','board_socket','LGA1700'),('setup','cooling','turbo')]:
        op='in' if key=='ram16' else 'gte' if key=='ram32' else 'eq'
        rules.append(dict(action='include',bom_item_id=positions[key],when=[condition(parameter,value,op)]))
    rules += [
        dict(action='quantity',bom_item_id=positions['ram16'],quantity='2',when=[condition('ram_gb','32','lte')]),
        dict(action='quantity',bom_item_id=positions['ram32'],quantity='2',when=[condition('ram_gb','64','gte')]),
        dict(action='exclude',bom_item_id=positions['fan'],when=[condition('cooling','std')]),
        dict(action='quantity',bom_item_id=positions['fan'],quantity='2',when=[condition('ram_gb','64','gte')]),
        dict(action='forbid',when=[condition('ram_gb','64'),condition('cooling','std')],message='64 ГБ требуют усиленного охлаждения'),
        dict(action='require',when=[condition('cpu_socket','AM5')],requirements=[condition('board_socket','AM5')],message='CPU и плата должны иметь совместимый сокет AM5'),
        dict(action='require',when=[condition('cpu_socket','LGA1700')],requirements=[condition('board_socket','LGA1700')],message='CPU и плата должны иметь совместимый сокет LGA1700'),
    ]
    body=dict(name='Типовой ПК'+tag,parameters=[
        dict(code='ram_gb',name='Объём памяти, ГБ',type='integer',minimum='32',maximum='64',values=['32','64']),
        dict(code='cpu_socket',name='Сокет процессора',type='enum',values=['AM5','LGA1700']),
        dict(code='board_socket',name='Сокет платы',type='enum',values=['AM5','LGA1700']),
        dict(code='cooling',name='Охлаждение',type='enum',values=['std','turbo']),
    ],rules=rules)
    response=client.post(f"/database/product-versions/{versions['pc']['id']}/configuration-templates",headers=headers,json=body)
    assert response.status_code==201,response.text
    return dict(products=products,versions=versions,positions=positions,template=response.json(),body=body,unit=unit)


@pytest.fixture
def configurable_pc(app_client,admin_headers,root_category):
    return build_configuration_fixture(app_client,admin_headers,root_category['id'])


CONFIG32=dict(ram_gb='32',cpu_socket='AM5',board_socket='AM5',cooling='std')
CONFIG64=dict(ram_gb='64',cpu_socket='AM5',board_socket='AM5',cooling='turbo')


def test_nested_configuration_and_variant_norms(app_client,admin_headers,configurable_pc):
    fixture=configurable_pc
    template=fixture['template']
    preview_url=f"/database/configuration-templates/{template['id']}/preview"
    saved=[]
    for configuration,name,ram_key,cost in [(CONFIG32,'32 ГБ','ram16','1700'),(CONFIG64,'64 ГБ','ram32','1980')]:
        response=app_client.post(preview_url,json={'configuration':configuration})
        assert response.status_code==200,response.text
        view=response.json()
        rows=view['tree']
        ram=next(row for row in rows if row['product']['id']==fixture['products'][ram_key]['id'])
        assert ram['level']==2 and Decimal(ram['quantity'])==2 and Decimal(ram['calculated_quantity'])==2
        assert len([row for row in rows if row['product']['id'] in {fixture['products']['ram16']['id'],fixture['products']['ram32']['id']}])==1
        assert Decimal(view['calculation']['total_cost'])==Decimal(cost)
        response=app_client.post(f"/database/configuration-templates/{template['id']}/variants",headers=admin_headers,json={'name':name,'configuration':configuration})
        assert response.status_code==201,response.text
        variant=response.json()
        saved.append(variant)
        assert app_client.get(f"/database/configuration-variants/{variant['id']}/bom").json()==rows
        assert app_client.post(f"/database/configuration-variants/{variant['id']}/calculate",json={}).json()==view['calculation']
    response=app_client.post(f"/database/configuration-variants/{saved[1]['id']}/calculate",json={'production_quantity':'3'})
    assert response.status_code==200,response.text
    result=response.json()
    assert Decimal(result['total_cost'])==5940 and Decimal(result['services_cost'])==60
    ram=next(row for row in result['items'] if row['product']['id']==fixture['products']['ram32']['id'])
    assert Decimal(ram['quantity'])==6
    tree=app_client.get(f"/database/configuration-variants/{saved[1]['id']}/bom",params={'production_quantity':'3'}).json()
    assert next(Decimal(row['calculated_quantity']) for row in tree if row['product']['id']==fixture['products']['ram32']['id'])==6
    assert len(app_client.get(f"/database/configuration-templates/{template['id']}/variants").json())==2
    assert app_client.get(f"/database/products/{fixture['products']['pc']['id']}/configuration-templates").json()[0]['id']==template['id']


def test_incompatible_forbidden_and_invalid_configuration_do_not_create_variant(app_client,admin_headers,configurable_pc):
    template=configurable_pc['template']
    url=f"/database/configuration-templates/{template['id']}"
    for config in [CONFIG32|{'board_socket':'LGA1700'},CONFIG64|{'cooling':'std'},CONFIG32|{'ram_gb':'128'},
                   CONFIG32|{'ram_gb':'33'},CONFIG32|{'ram_gb':'NaN'},CONFIG32|{'extra':'x'},
                   {key:value for key,value in CONFIG32.items() if key!='ram_gb'}]:
        for suffix,headers,body in [('preview',{},dict(configuration=config)),('variants',admin_headers,dict(name='Ошибка',configuration=config))]:
            response=app_client.post(url+'/'+suffix,headers=headers,json=body)
            assert response.status_code==400,response.text
        assert app_client.get(url+'/variants').json()==[]


def test_configuration_roles_bad_templates_and_missing_references(app_client,admin_headers,user_headers,configurable_pc):
    fixture=configurable_pc
    template=fixture['template']
    create_url=f"/database/product-versions/{fixture['versions']['pc']['id']}/configuration-templates"
    variant_url=f"/database/configuration-templates/{template['id']}/variants"
    for headers,expected in [({},401),(user_headers,403)]:
        assert app_client.post(create_url,headers=headers,json=fixture['body']).status_code==expected
        assert app_client.post(variant_url,headers=headers,json=dict(name='32',configuration=CONFIG32)).status_code==expected
    preview=f"/database/configuration-templates/{template['id']}/preview"
    assert app_client.post(preview,headers=user_headers,json={'configuration':CONFIG32}).status_code==200
    for rules in [[dict(action='include',bom_item_id=999999,when=[])],
                  [dict(action='include',bom_item_id=fixture['positions']['ram16'],when=[condition('missing','32')])],
                  [dict(action='include',bom_item_id=fixture['positions']['ram16'],when=[condition('cpu_socket','32','gte')])]]:
        response=app_client.post(create_url,headers=admin_headers,json=fixture['body']|dict(name='Ошибка',rules=rules))
        assert response.status_code==400,response.text
    for path in ['/database/configuration-templates/999999','/database/configuration-variants/999999','/database/configuration-variants/999999/bom','/database/products/999999/configuration-templates']:
        assert app_client.get(path).status_code==404
    assert app_client.post('/database/configuration-templates/999999/preview',json={'configuration':CONFIG32}).status_code==404
    assert app_client.post(preview,json={'configuration':CONFIG32|{'ram_gb':32}}).status_code==422
    assert app_client.post(preview,json={'configuration':CONFIG32,'production_quantity':'0'}).status_code==422
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses=list(pool.map(lambda _:app_client.post(variant_url,headers=admin_headers,json=dict(name='Один вариант',configuration=CONFIG32)),range(2)))
    assert sorted(response.status_code for response in responses)==[201,400]


def test_saved_variant_freezes_catalogue_and_new_template(app_client,admin_headers,configurable_pc):
    fixture=configurable_pc
    url=f"/database/configuration-templates/{fixture['template']['id']}"
    variant=app_client.post(url+'/variants',headers=admin_headers,json={'name':'Снимок','configuration':CONFIG32}).json()
    bom_url=f"/database/configuration-variants/{variant['id']}/bom"
    calc_url=f"/database/configuration-variants/{variant['id']}/calculate"
    before_tree=app_client.get(bom_url).json()
    before_calc=app_client.post(calc_url,json={}).json()
    response=app_client.patch(f"/database/products/{fixture['products']['ram16']['id']}",headers=admin_headers,json={'price':'999','name':'Новая память','quantity':0})
    assert response.status_code==200,response.text
    body=fixture['body']|dict(name='Новый шаблон',rules=[])
    response=app_client.post(f"/database/product-versions/{fixture['versions']['pc']['id']}/configuration-templates",headers=admin_headers,json=body)
    assert response.status_code==201,response.text
    assert app_client.get(bom_url).json()==before_tree
    assert app_client.post(calc_url,json={}).json()==before_calc
    assert app_client.get(f"/database/configuration-variants/{variant['id']}").json()['configuration']==CONFIG32
    assert app_client.post(calc_url,json={'category_id':fixture['products']['pc']['category_id']}).json()['items']==before_calc['items']
    assert app_client.post(calc_url,json={'category_id':999999}).status_code==404


def test_repeated_paths_and_empty_configured_assembly(app_client,admin_headers,configurable_pc):
    fixture=configurable_pc
    pc=fixture['products']['pc']
    body=fixture['body']|dict(name='Без памяти',rules=[dict(action='exclude',bom_item_id=fixture['positions'][key],when=[]) for key in ['ram16','ram32']])
    response=app_client.post(f"/database/product-versions/{fixture['versions']['pc']['id']}/configuration-templates",headers=admin_headers,json=body)
    assert response.status_code==201,response.text
    view=app_client.post(f"/database/configuration-templates/{response.json()['id']}/preview",json={'configuration':CONFIG32}).json()
    memory=next(row for row in view['tree'] if row['product']['id']==fixture['products']['memory']['id'])
    assert not memory['is_leaf'] and Decimal(memory['line_cost'])==0
    assert fixture['products']['memory']['id'] not in {row['product']['id'] for row in view['calculation']['items']}
    # Один и тот же вложенный узел проходит по двум независимым путям.
    wrapper=app_client.post('/database/products',headers=admin_headers,json=dict(name='Дополнительный узел',category_id=pc['category_id'],price='9999',quantity=0,product_kind='assembly')).json()
    wrapper_version=approve(app_client,admin_headers,make_version(app_client,admin_headers,wrapper['id'],[make_item(fixture['versions']['memory'],fixture['unit'])]))
    version=make_version(app_client,admin_headers,pc['id'],[
        make_item(fixture['versions']['memory'],fixture['unit'],position=0),
        make_item(wrapper_version,fixture['unit'],position=1,quantity='1.5'),
    ])
    approve(app_client,admin_headers,version)
    rules=[rule for rule in fixture['body']['rules'] if rule.get('bom_item_id') in {fixture['positions']['ram16'],fixture['positions']['ram32']}]
    response=app_client.post(f"/database/product-versions/{version['id']}/configuration-templates",headers=admin_headers,json=fixture['body']|dict(name='Два узла',rules=rules))
    assert response.status_code==201,response.text
    response=app_client.post(f"/database/configuration-templates/{response.json()['id']}/preview",json={'configuration':CONFIG32})
    assert response.status_code==200,response.text
    view=response.json()
    ram=[row for row in view['tree'] if row['product']['id']==fixture['products']['ram16']['id']]
    assert len(ram)==2 and ram[0]['path']!=ram[1]['path']
    assert sum(Decimal(row['calculated_quantity']) for row in ram)==5
    assert Decimal(view['calculation']['items'][0]['quantity'])==5
    assert Decimal(view['calculation']['total_cost'])==500


def test_variant_fractional_norm_uses_original_factors(api, app_client, admin_headers, root_category):
    unit = api.create_unit('Штуки', 'шт')
    leaf = api.create_product(root_category['id'], 'Деталь', price='9')
    root = api.create_product(root_category['id'], 'Изделие')
    leaf_version = approve(app_client, admin_headers, make_version(app_client, admin_headers, leaf['id']))
    root_version = approve(app_client, admin_headers, make_version(
        app_client, admin_headers, root['id'], [make_item(leaf_version, unit, '1', '3')]))
    template = app_client.post(f"/database/product-versions/{root_version['id']}/configuration-templates",
        headers=admin_headers, json={'name': 'Шаблон', 'parameters': [
            {'code': 'size', 'name': 'Размер', 'type': 'enum', 'values': ['S']}], 'rules': []}).json()
    variant_response = app_client.post(f"/database/configuration-templates/{template['id']}/variants",
        headers=admin_headers, json={'name': 'Вариант', 'configuration': {'size': 'S'}})
    assert variant_response.status_code == 201, variant_response.text
    variant = variant_response.json()
    result = app_client.post(f"/database/configuration-variants/{variant['id']}/calculate",
                             json={'production_quantity': '3'})
    assert result.status_code == 200, result.text
    assert Decimal(result.json()['items'][0]['quantity']) == 1
    assert Decimal(result.json()['total_cost']) == 9


def test_multiple_quantity_rules_and_overlapping_conditions(app_client, admin_headers, configurable_pc):
    fixture = configurable_pc
    item_id = fixture['positions']['fan']
    rules = [dict(action='quantity', bom_item_id=item_id, quantity=quantity,
                  when=[condition('ram_gb', value)])
             for value, quantity in [('32', '2'), ('64', '6')]]
    url = f"/database/product-versions/{fixture['versions']['pc']['id']}/configuration-templates"
    body = fixture['body'] | {'name': 'Несколько количеств', 'rules': rules}
    response = app_client.post(url, headers=admin_headers, json=body)
    assert response.status_code == 201, response.text
    template_id = response.json()['id']
    for configuration, quantity in [(CONFIG32, 2), (CONFIG64, 6)]:
        response = app_client.post(f'/database/configuration-templates/{template_id}/preview',
                                   json={'configuration': configuration})
        assert response.status_code == 200, response.text
        fan = next(item for item in response.json()['tree'] if item['id'] == item_id)
        assert Decimal(fan['quantity']) == quantity
        response = app_client.post(f'/database/configuration-templates/{template_id}/variants',
                                   headers=admin_headers, json={'name': str(quantity), 'configuration': configuration})
        assert response.status_code == 201, response.text
    body['name'] = 'Пересекающиеся условия'
    body['rules'].append(dict(action='quantity', bom_item_id=item_id, quantity='3', when=[]))
    response = app_client.post(url, headers=admin_headers, json=body)
    assert response.status_code == 201, response.text
    template_id = response.json()['id']
    for suffix, payload, headers in [
        ('preview', {'configuration': CONFIG32}, {}),
        ('variants', {'name': 'Конфликт', 'configuration': CONFIG32}, admin_headers),
    ]:
        response = app_client.post(f'/database/configuration-templates/{template_id}/{suffix}',
                                   headers=headers, json=payload)
        assert response.status_code == 400, response.text
        assert 'несколько правил количества' in response.json()['detail']
    assert app_client.get(f'/database/configuration-templates/{template_id}/variants').json() == []
