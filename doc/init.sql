create database mysql_master;
create database mysql_slave;

drop table if exists mysql_master.shedlock;
create table if not exists mysql_master.shedlock
(
    name       varchar(64)  not null,
    lock_until timestamp(3) not null,
    locked_at  timestamp(3) not null default current_timestamp(3),
    locked_by  varchar(255) not null,
    primary key (name)
);

drop table if exists mysql_master.sys_job;
create table mysql_master.sys_job
(
    id       bigint primary key auto_increment,
    job_name varchar(100),
    cron     varchar(100),
    enable   tinyint,
    create_time timestamp(3) not null default current_timestamp(3),
    update_time timestamp(3) not null default current_timestamp(3) on update current_timestamp(3),
    unique key (job_name)
);

insert into mysql_master.sys_job (job_name, cron, enable)
values ('syncUser', '0/10 * * * * ?', 1),
       ('clearLog', '0/20 * * * * ?', 1);

select * from mysql_master.sys_job;

drop table if exists mysql_master.people;
create table mysql_master.people
(
    id       bigint                                  not null auto_increment comment '自增id',
    username varchar(100) collate utf8mb4_unicode_ci not null default '' comment '用户名',
    age      int                                     not null default 0 comment '年龄',
    roles    varchar(300) collate utf8mb4_unicode_ci not null default '' comment '角色, 多个逗号分隔',
    primary key (id)
) engine = innodb
  default charset = utf8mb4
  collate = utf8mb4_unicode_ci;

drop table if exists mysql_slave.people;
create table mysql_slave.people
(
    id       bigint                                  not null auto_increment comment '自增id',
    username varchar(100) collate utf8mb4_unicode_ci not null default '' comment '用户名',
    age      int                                     not null default 0 comment '年龄',
    roles    varchar(300) collate utf8mb4_unicode_ci not null default '' comment '角色, 多个逗号分隔',
    primary key (id)
) engine = innodb
  default charset = utf8mb4
  collate = utf8mb4_unicode_ci;

show tables;

insert into mysql_master.people(username, age, roles)
values ('master', 1, 'master,master');

insert into mysql_slave.people(username, age, roles)
values ('slave', 2, 'slave,slave');

select * from mysql_master.people;
select * from mysql_slave.people;