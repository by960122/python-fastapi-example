"""表行模型(非 ORM): 与表结构一一对应的 Pydantic 模型, 供 Repository 行映射.

本工程选择 raw SQL 而非 ORM: 小表关联直接写 SQL 更直观;
行模型在演示规模下兼作 VO, 出入参字段分化后再拆 schemas.
"""