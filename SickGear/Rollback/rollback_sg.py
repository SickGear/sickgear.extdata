# SickGear Rollback Module

import os
import stat
import time

import sickgear
from sickgear import common, classes, db, logger
from sickgear.helpers import copy_file


# noinspection PyUnreachableCode
if False:
    from os import DirEntry
    from typing import AnyStr, List, Union

integer_types = (int, )

def list_filter(*args):
    return list(filter(*args))

def iteritems(d, **kw):
    return iter(d.items(**kw))


class ImageRollback(object):
    def __init__(self):
        self.support_load_msg = hasattr(classes, 'LoadingMessage')
        # import sickgear
        import ast
        import copy
        from sickgear.config import check_setting_str
        actual_cache_dir = check_setting_str(sickgear.CFG, 'General', 'cache_dir', 'cache')

        # unless they specify, put the cache dir inside the data dir
        if not os.path.isabs(actual_cache_dir):
            cache_dir = os.path.join(sickgear.DATA_DIR, actual_cache_dir)
        else:
            cache_dir = actual_cache_dir
        sickgear.CACHE_DIR = cache_dir
        sickgear.FANART_RATINGS = check_setting_str(sickgear.CFG, 'GUI', 'fanart_ratings', None)
        if None is not sickgear.FANART_RATINGS:
            sickgear.FANART_RATINGS = ast.literal_eval(sickgear.FANART_RATINGS or '{}')
        else:
            sickgear.FANART_RATINGS = ast.literal_eval(
                check_setting_str(sickgear.CFG, 'GUI', 'backart_ratings', None) or '{}')
        self.fanart_ratings = copy.deepcopy(sickgear.FANART_RATINGS)
        self.cache_dir = cache_dir

    def log_load_msg(self, msg):
        load_msg = 'Downgrading images to production version'
        if self.support_load_msg:
            classes.loading_msg.set_msg_progress(load_msg, msg)

    @staticmethod
    def _count_files_dirs(base_dir):
        from os import scandir
        f = d = 0
        try:
            for e in scandir(base_dir):
                if e.is_file():
                    f += 1
                elif e.is_dir():
                    d += 1
        except OSError as e:
            logger.log('Unable to count files %s / %s' % (repr(e), e), logger.WARNING)
        return f, d

    def _set_progress(self, p_text, c, s):
        ps = None
        if 0 == s:
            ps = 0
        elif 1 == s and 0 == c:
            ps = 100
        elif 1 > c % s:
            ps = c / s
        if None is not ps:
            self.log_load_msg('{!s} {:6.2f}%'.format(p_text, ps))

    def downgrade_old_naming(self):
        from os import scandir
        import re
        try:
            from sickgear.helpers import move_file
        except ImportError:
            """ deprecated_item, remove in 2020 """
            # noinspection PyPep8Naming
            from sickgear.helpers import moveFile as move_file
        try:
            from sickgear.indexers.indexer_config import INDEXER_TVDB as TVINFO_TVDB, INDEXER_TVRAGE as TVINFO_TVRAGE
        except ImportError:
            from sickgear.indexers.indexer_config import TVINFO_TVDB, TVINFO_TVRAGE

        # import sickgear

        if self.fanart_ratings:
            ne = {}
            old_k_r = re.compile(r'(\d+):(\d+)')
            for k, v in iteritems(self.fanart_ratings):
                nk = old_k_r.search(k)
                if nk:
                    if int(nk.group(1)) in [TVINFO_TVDB, TVINFO_TVRAGE]:
                        ne[nk.group(2)] = self.fanart_ratings[k]
            self.fanart_ratings = ne
            sickgear.CFG.setdefault('GUI', {})['fanart_ratings'] = '%s' % ne
            sickgear.CFG.write()
            sickgear.FANART_RATINGS = ne

        old_image_cache_dir = os.path.join(self.cache_dir, 'images')
        new_image_cache_dir = os.path.join(old_image_cache_dir, 'shows')
        if os.path.isdir(new_image_cache_dir):
            logger.log('Rollback image names')
            if not os.path.isdir(os.path.join(old_image_cache_dir, 'thumbnails')):
                try:
                    os.makedirs(os.path.join(old_image_cache_dir, 'thumbnails'))
                except (BaseException, Exception):
                    pass
            sd = re.compile(r'^(\d+)-(\d+)$')
            fc, dc = self._count_files_dirs(new_image_cache_dir)
            step = dc / float(100)
            cf = 0
            p_text = 'Shows'
            self._set_progress(p_text, 0, 0)
            for entry in scandir(new_image_cache_dir):
                if entry.is_dir():
                    cf += 1
                    self._set_progress(p_text, cf, step)
                    old_id = sd.search(entry.name)
                    if old_id:
                        if int(old_id.group(1)) not in (TVINFO_TVDB, TVINFO_TVRAGE):
                            continue
                        for d_entry in scandir(entry.path):
                            if d_entry.is_file():
                                new_name = os.path.join(old_image_cache_dir,
                                                 '%s.%s' % (old_id.group(2), d_entry.name))
                                try:
                                    move_file(d_entry.path, new_name)
                                except (BaseException, Exception):
                                    pass
                            elif d_entry.is_dir():
                                if 'fanart' == d_entry.name:
                                    new_dir_name = os.path.join(old_image_cache_dir, 'fanart', old_id.group(2))
                                    try:
                                        move_file(d_entry.path, new_dir_name)
                                    except (BaseException, Exception):
                                        continue
                                    try:
                                        rename_args = []
                                        for n_entry in list_filter(lambda n_e: n_e.is_file(), scandir(new_dir_name)):
                                            # prevent renaming items that already start with id
                                            if n_entry.name.startswith(old_id.group(2)):
                                                continue
                                            rename_args += [
                                                (n_entry.path,
                                                 os.path.join(new_dir_name, '%s.%s' % (old_id.group(2), n_entry.name)))
                                            ]
                                    except OSError as e:
                                        logger.log('Unable to stat dirs %s / %s' % (repr(e), e), logger.WARNING)
                                    else:
                                        for args in rename_args:
                                            try:
                                                move_file(*args)
                                            except (BaseException, Exception):
                                                pass
                                elif 'thumbnails' == d_entry.name:
                                    for s_entry in scandir(d_entry.path):
                                        new_name = os.path.join(old_image_cache_dir, 'thumbnails',
                                                                '%s.%s' % (old_id.group(2), s_entry.name))
                                        try:
                                            move_file(s_entry.path, new_name)
                                        except (BaseException, Exception):
                                            pass
                                    # delete empty dir
                                    try:
                                        os.rmdir(d_entry.path)
                                    except (BaseException, Exception):
                                        pass
                    # delete empty dir
                    try:
                        os.rmdir(entry.path)
                    except (BaseException, Exception):
                        pass
            # delete empty dir
            try:
                os.rmdir(new_image_cache_dir)
            except (BaseException, Exception):
                pass
            self._set_progress(p_text, 0, 1)


class RollbackBase(object):
    def __init__(self):
        self.rollback_version = None
        self.support_load_msg = hasattr(classes, 'LoadingMessage')
        self.filename = ''
        self.backup_filename = ''

    def log_load_msg(self, msg, default_msg=''):
        load_msg = getattr(self, 'load_msg', default_msg)
        if self.support_load_msg:
            classes.loading_msg.set_msg_progress(load_msg, msg)
        logger.log('%s: %s' % (load_msg, msg))

    def make_backup(self):
        copy_file(self.filename, self.backup_filename)

    def remove_backup(self):
        self._delete_file(self.backup_filename)

    def restore_backup(self):
        if (os.path.isfile(self.backup_filename) and
                os.path.isfile(self.filename)):
            if self._delete_file(self.filename):
                copy_file(self.backup_filename, self.filename)
                self.remove_backup()

    def _delete_file(self, path_file):
        if self._chmod_file(path_file):
            try:
                os.remove(path_file)
                if not os.path.isfile(path_file):
                    return True
            except (BaseException, Exception):
                pass

    @staticmethod
    def _chmod_file(path_file):
        if os.path.isfile(path_file):
            file_attribute = os.stat(path_file)[0]
            if not file_attribute & stat.S_IWRITE:
                # file is read-only, so make it writeable
                try:
                    os.chmod(path_file, stat.S_IWRITE)
                    file_attribute = os.stat(path_file)[0]
                except OSError:
                    pass
            if file_attribute & stat.S_IWRITE:
                return True

    def run(self, rollback_version, raise_exception=False):
        self.rollback_version = rollback_version
        self.make_backup()


class ConfigFile(RollbackBase):
    def __init__(self):
        super(ConfigFile, self).__init__()
        self.filename = sickgear.CFG.filename
        self.backup_filename = '%s.bak' % self.filename
        self.config_versions = {20: self.rollback_v20, 25: self.rollback_v25}

    def rollback_v20(self):
        global sickgear
        growl_host = sickgear.CFG['Growl']['growl_host']
        new_host, new_pass = '', ''
        if growl_host:
            h = growl_host.split(',')[0].strip().split('@')
            if 2 == len(h):
                new_host = h[1]
                new_pass = h[0]
            else:
                new_host = h[0]
        if new_pass:
            sickgear.CFG['Growl']['growl_password'] = self.encrypt(new_pass)

        sickgear.CFG['Growl']['growl_host'] = new_host

        sickgear.CFG['General']['config_version'] = 19
        sickgear.CFG.write()
        sickgear.GROWL_HOST = new_host
        sickgear.GROWL_PASSWORD = new_pass

    @staticmethod
    def rollback_v25():
        # 25 changed a usenet retention of 500, the old default, to 5000; the value stays
        sickgear.CFG['General']['config_version'] = 24
        sickgear.CFG.write()

    # Encryption Functions
    def encrypt(self, data, do_decrypt=False):
        encryption_version = self.check_setting_int(sickgear.CFG, 'General', 'encryption_version', 0)
        if 1 != encryption_version:
            # Version 0: Plain text
            return data
        import uuid
        from itertools import cycle
        from base64 import decodebytes, encodebytes
        b64decodebytes = decodebytes
        b64encodebytes = encodebytes
        unique_key1 = hex(uuid.getnode() ** 2)  # Used in encryption v1
        # Version 1: Simple XOR encryption (this is not very secure, but works)
        if do_decrypt:
            return ''.join([chr(ord(x) ^ ord(y)) for (x, y) in zip(b64decodebytes(data), cycle(unique_key1))])

        return b64encodebytes(
            ''.join([chr(ord(x) ^ ord(y)) for (x, y) in zip(data, cycle(unique_key1))])).strip()

    @staticmethod
    def check_setting_int(config, cfg_name, item_name, def_val):
        try:
            my_val = int(config[cfg_name][item_name])
        except(BaseException, Exception):
            my_val = def_val
            try:
                config[cfg_name][item_name] = my_val
            except(BaseException, Exception):
                config[cfg_name] = {}
                config[cfg_name][item_name] = my_val
        logger.log('%s -> %s' % (item_name, my_val), logger.DEBUG)
        return my_val

    def log_load_msg(self, msg, **kwargs):
        super(ConfigFile, self).log_load_msg(msg, default_msg='Downgrading config.ini')

    def run(self, rollback_version, raise_exception=False):
        super(ConfigFile, self).run(rollback_version, raise_exception)
        try:
            c_version = self.check_setting_int(sickgear.CFG, 'General', 'config_version', 0)
            while c_version > self.rollback_version:
                self.log_load_msg('Version %s' % c_version)
                if c_version not in self.config_versions:
                    break
                self.config_versions[c_version]()
                c_version = self.check_setting_int(sickgear.CFG, 'General', 'config_version', 0)
            if c_version == self.rollback_version:
                self.log_load_msg('Finished version %s' % c_version)
                self.remove_backup()
            else:
                self.log_load_msg('Failed version %s, restoring and exiting' % c_version)
                self.restore_backup()
                time.sleep(3)
        except (BaseException, Exception):
            self.restore_backup()
            if raise_exception:
                raise


class DBRollbackBase(RollbackBase):
    def __init__(self, dbname):
        super(DBRollbackBase, self).__init__()
        self.db_versions = {}
        self.db_name = dbname
        self.my_db = db.DBConnection(self.db_name)
        self.filename = db.db_filename(self.db_name)
        self.backup_filename = db.db_filename(self.db_name, 'bak')

    def log_load_msg(self, msg, **kwargs):
        super(DBRollbackBase, self).log_load_msg(msg, default_msg='Downgrading %s to production version' % self.db_name)

    def remove_table(self, name):
        if self.my_db.has_table(name):
            self.my_db.action('DROP TABLE' + ' [%s]' % name)

    def remove_index(self, table, name):
        if self.my_db.has_index(table, name):
            self.my_db.action('DROP INDEX' + ' [%s]' % name)

    def remove_column(self, table, column):
        # type: (AnyStr, Union[AnyStr, List[AnyStr]]) -> None
        # get old table columns and store the ones we want to keep
        result = self.my_db.select('pragma table_info([%s])' % table)
        columns_list = ([column], column)[isinstance(column, list)]
        kept_columns = list_filter(lambda col: col['name'] not in columns_list, result)
        # input sanitization
        if not kept_columns:
            raise ValueError('No table columns found, is table name correct: %s' % table)
        if result == kept_columns:
            raise ValueError('Column name not found: %s' % column)

        kept_names = [_c['name'] for _c in kept_columns]

        # the unique rules of the table, as UNIQUE on a column or UNIQUE (a, b), that use only kept columns
        uniques = []
        for cur_index in self.my_db.select('pragma index_list([%s])' % table):
            if 'u' == cur_index['origin']:
                cols = [_c['name'] for _c in self.my_db.select('pragma index_info([%s])' % cur_index['name'])]
                if cols and all(_c in kept_names for _c in cols):
                    uniques.append(cols)

        # copy the old table schema, column by column, with its not null, default and unique rules
        final = []
        for column in kept_columns:
            cl = ['[%s]' % column['name']] + ([], [column['type']])[bool(column['type'])]
            if column['notnull']:
                cl.append('NOT NULL')
            if None is not column['dflt_value']:
                cl.append('DEFAULT %s' % column['dflt_value'])
            if [column['name']] in uniques:
                cl.append('UNIQUE')
            final.append(' '.join(cl))
        final += ['UNIQUE (%s)' % ', '.join('[%s]' % _c for _c in cols) for cols in uniques if 1 < len(cols)]
        pk = [_c['name'] for _c in sorted([_c for _c in kept_columns if 0 != int(_c['pk'])], key=lambda _c: _c['pk'])]
        if pk:
            final.append('PRIMARY KEY (%s)' % ', '.join('[%s]' % _c for _c in pk))

        kept_columns_names = ', '.join('[%s]' % _c for _c in kept_names)
        sql = 'CREATE TABLE [%s_new] (%s)' % (table, ', '.join(final))

        # create new temporary table and copy the old table data across, barring the removed column
        self.my_db.action(sql)
        # noinspection SqlResolve
        self.my_db.action('INSERT INTO [%s_new] SELECT %s FROM [%s]' % (table, kept_columns_names, table))

        # copy the old indexes from the old table
        # noinspection SqlResolve
        # an index of a unique rule has no sql, the new table makes it again from its rule
        result = self.my_db.select('SELECT sql FROM sqlite_master WHERE tbl_name=? AND type="index"'
                                   ' AND sql IS NOT NULL', [table])

        # remove the old table and rename the new table to take its place
        # noinspection SqlResolve
        self.my_db.action('DROP TABLE [%s]' % table)
        # noinspection SqlResolve
        self.my_db.action('ALTER TABLE [%s_new] RENAME TO [%s]' % (table, table))

        # write any indexes to the new table
        if 0 < len(result):
            for index in result:
                self.my_db.action(index['sql'])

        # vacuum the db as we will have a lot of space to reclaim after dropping tables
        self.my_db.action('VACUUM')

    def remove_existing_columns(self, table, columns):
        # type: (AnyStr, List[AnyStr]) -> None
        # remove the given columns that exist in table, so that a step can run again or clean up after an old test db
        if self.my_db.has_table(table):
            columns = [_c for _c in columns if self.my_db.has_column(table, _c)]
            if columns:
                self.remove_column(table, columns)

    def set_db_version(self, version):
        self.my_db.action('UPDATE' + ' db_version SET db_version = ?', [version])
        self.my_db.action('VACUUM')

    def is_test_db(self):
        return 100000 <= self.my_db.check_db_version()

    @staticmethod
    def get_person_dir():
        # type: (...) -> AnyStr
        return os.path.join(sickgear.CACHE_DIR, 'images', 'person')

    @staticmethod
    def get_characters_dir():
        # type: (...) -> AnyStr
        return os.path.join(sickgear.CACHE_DIR, 'images', 'characters')

    def run(self, rollback_version, raise_exception=False):
        self.rollback_version = rollback_version
        self.make_backup()
        try:
            c_version = self.my_db.check_db_version()
            base_db_is_test = self.is_test_db()
            if isinstance(rollback_version, integer_types):
                if (rollback_version < c_version or base_db_is_test) and c_version in self.db_versions:
                    while True:
                        if c_version not in self.db_versions:
                            break
                        self.db_versions[c_version]()
                        c_version = self.my_db.check_db_version()
                        if rollback_version >= c_version or base_db_is_test:
                            break
                if base_db_is_test:
                    if not self.is_test_db():
                        self.remove_backup()
                        return True
                elif rollback_version == c_version:
                    self.remove_backup()
                    return True
            self.restore_backup()
        except (BaseException, Exception):
            self.restore_backup()
            if raise_exception:
                raise
        return False


class FailedDb(DBRollbackBase):
    def __init__(self):
        DBRollbackBase.__init__(self, dbname='failed.db')
        self.db_versions = {
            # standalone test db rollbacks (db version >=100.000)
            100000: self.rollback_test_100000,
            100001: self.rollback_test_100001,
            # regular db rollbacks
            2: self.rollback_2,
            3: self.rollback_3,
            4: self.rollback_4,
        }

    # standalone test db rollbacks (always rollback to a production db)
    def rollback_test_100001(self):
        if 3 <= self.rollback_version < 100000:
            # special case: switch from test coreid to released production
            self.log_load_msg('Switching db version number')
            return self.set_db_version(3)
        self.log_load_msg('Remove puid, client, client_uid')
        self.remove_column('history', ['puid', 'client', 'client_uid'])
        self.remove_column('failed', ['puid', 'client', 'client_uid'])
        self.set_db_version(2)

    # standalone test db rollbacks (always rollback to a production db)
    def rollback_test_100000(self):
        if 2 <= self.rollback_version < 100000:
            # special case: switch from test coreid to released production
            self.log_load_msg('Switching db version number')
            return self.set_db_version(2)
        self.log_load_msg('Downgrading history table')
        self.my_db.mass_action([['ALTER TABLE history RENAME TO backup_history'],
                                ['CREATE TABLE history (date NUMERIC, size NUMERIC, `release` TEXT, provider TEXT, '
                                 'old_status NUMERIC, showid NUMERIC, season NUMERIC, episode NUMERIC)'],
                                ['REPLACE INTO history (date, size, `release`, provider, old_status, showid, '
                                 'season, episode) SELECT date, size, `release`, provider, old_status, showid, '
                                 'season, episode FROM backup_history WHERE indexer IN (0,1,2)'],
                                ['DELETE FROM backup_history WHERE indexer IN (0,1,2)'],
                                ])
        self.set_db_version(1)

    def rollback_4(self):
        self.log_load_msg('Remove nzb_hash')
        for cur_table in ('history', 'failed'):
            self.remove_existing_columns(cur_table, ['nzb_hash'])
        self.set_db_version(3)

    def rollback_3(self):
        # same as 100001
        self.rollback_test_100001()

    def rollback_2(self):
        # same as 100000
        self.rollback_test_100000()


class CacheDb(DBRollbackBase):
    def __init__(self):
        DBRollbackBase.__init__(self, dbname='cache.db')
        self.db_versions = {
            # standalone test db rollbacks (db version >=100.000)
            100000: self.rollback_test_100000,
            100001: self.rollback_test_100001,
            100002: self.rollback_test_100002,
            100003: self.rollback_test_100003,
            # regular db rollbacks
            3: self.rollback_3,
            4: self.rollback_4,
            5: self.rollback_5,
            6: self.rollback_6,
            7: self.rollback_7,
            8: self.rollback_8,
            9: self.rollback_9,
            10: self.rollback_10,
        }

    def remove_queue_size_profile(self):
        # undo 9 -> 10
        self.log_load_msg('Remove column size_profile from show_queue')
        self.remove_existing_columns('show_queue', ['size_profile'])

    def refill_provider_cache(self):
        # the older code reads provider_cache, so it gets the releases of a release_cache with their full links
        if not self.my_db.has_table('release_cache') or not self.my_db.has_table('provider_cache'):
            return
        self.log_load_msg('Refill provider_cache from release_cache')
        new_cols = [_c['name'] for _c in self.my_db.select('pragma table_info([release_cache])')]
        cols = [_c['name'] for _c in self.my_db.select('pragma table_info([provider_cache])')
                if 'url' == _c['name'] or _c['name'] in new_cols]
        has_link = self.my_db.has_table('release_link')
        url = ("COALESCE(l.prefix, '') || c.link || COALESCE(l.suffix, '')", 'c.link')[not has_link]
        self.my_db.mass_action([
            ['DELETE FROM provider_cache'],
            ['INSERT OR IGNORE INTO provider_cache ([%s]) SELECT %s FROM release_cache c%s' % (
                '], ['.join(cols), ', '.join([('c.[%s]' % _c, url)['url' == _c] for _c in cols]),
                ('', ' LEFT JOIN release_link l ON l.link_id = c.link_id')[has_link])]])

    def remove_queue_words(self):
        # undo 8 -> 9
        self.log_load_msg('Remove word columns from show_queue')
        self.remove_existing_columns('show_queue', ['rls_ignore_words', 'rls_require_words',
                                                    'rls_global_exclude_ignore', 'rls_global_exclude_require'])

    def remove_provider_cache_size_uid(self):
        # undo 7 -> 8
        self.log_load_msg('Remove columns from provider_cache')
        self.remove_existing_columns('provider_cache', ['size', 'uid'])

    def rollback_test_100003(self):
        # a test db has the data of production 10, and gets one step to reach its target
        target = 7
        if 7 <= self.rollback_version < 100000:
            target = min(self.rollback_version, 10)
        if 10 == target:
            # special case: switch from test to released production
            self.log_load_msg('Switching db version number')
        if 10 > target:
            self.remove_queue_size_profile()
        if 9 > target:
            self.remove_queue_words()
        if 8 > target:
            self.remove_provider_cache_size_uid()
        self.set_db_version(target)

    def rollback_test_100002(self):
        if 7 <= self.rollback_version < 100000:
            # special case: switch from test coreid to released production
            self.log_load_msg('Switching db version number')
            return self.set_db_version(7)
        self.log_load_msg('Removing tables: people_queue, search_queue')
        self.remove_table('people_queue')
        self.remove_index('people_queue', 'idx_people_queue')
        self.remove_index('people_queue', 'idx_people_queue_uid')
        self.remove_table('search_queue')
        self.remove_index('search_queue', 'idx_search_queue')
        self.remove_index('search_queue', 'idx_search_queue_uid')
        self.remove_table('show_queue')
        self.remove_index('show_queue', 'idx_show_queue')
        self.remove_index('show_queue', 'idx_show_queue_uid')
        self.set_db_version(6)

    def rollback_test_100001(self):
        if 6 <= self.rollback_version < 100000:
            # special case: switch from test coreid to released production
            self.log_load_msg('Switching db version number')
            return self.set_db_version(6)
        self.log_load_msg('Removing tables: connection_fails, connection_fails_count')
        self.remove_table('connection_fails')
        self.remove_table('connection_fails_count')
        self.set_db_version(5)

    # standalone test db rollbacks (always rollback to a production db)
    def rollback_test_100000(self):
        if 5 <= self.rollback_version < 100000:
            # special case: switch from test coreid to released production
            self.log_load_msg('Switching db version number')
            return self.set_db_version(5)
        self.log_load_msg('Recreating provider_cache table')
        self.my_db.mass_action([['DROP TABLE provider_cache'],
                                ['CREATE TABLE provider_cache (provider TEXT ,name TEXT, season NUMERIC, '
                                 'episodes TEXT, indexerid NUMERIC, url TEXT UNIQUE, time NUMERIC, quality TEXT, '
                                 'release_group TEXT, version NUMERIC)']
                                ])
        self.set_db_version(4)  # set production db version

    # regular db rollbacks
    def rollback_10(self):
        # a cache.db of an earlier test build at 10 can hold release_cache, its rows go back to provider_cache
        self.refill_provider_cache()
        self.remove_queue_size_profile()
        self.set_db_version(9)

    def rollback_9(self):
        self.remove_queue_words()
        self.set_db_version(8)

    def rollback_8(self):
        # also removes what a db of the old combined version 8 can hold
        self.remove_queue_size_profile()
        self.remove_queue_words()
        self.remove_provider_cache_size_uid()
        self.set_db_version(7)

    # regular db rollbacks
    def rollback_7(self):
        # same as test 100002
        self.rollback_test_100002()

    def rollback_6(self):
        # same as test 100001
        self.rollback_test_100001()

    def rollback_5(self):
        # same as test 100000
        self.rollback_test_100000()

    def rollback_4(self):
        self.remove_table('providererrors')
        self.remove_table('providererrorcount')
        self.remove_table('provider_fails')
        self.remove_table('provider_fails_count')

        self.set_db_version(3)

    def rollback_3(self):
        if not self.my_db.has_table('scene_exceptions'):
            self.my_db.action('CREATE TABLE scene_exceptions (exception_id INTEGER PRIMARY KEY, '
                              + 'indexer_id INTEGER KEY, show_name TEXT, season NUMERIC, custom NUMERIC)')

        if not self.my_db.has_table('scene_exceptions_refresh'):
            self.my_db.action('CREATE TABLE scene_exceptions_refresh (list TEXT PRIMARY KEY, '
                              + 'last_refreshed INTEGER)')

        self.remove_table('backlogparts')
        self.remove_table('lastrecentsearch')
        self.set_db_version(2)


class SnatchDb(DBRollbackBase):
    # snatch.db, the releases the snatch cache keeps; it starts at 1
    def __init__(self):
        DBRollbackBase.__init__(self, dbname='snatch.db')
        self.db_versions = {
            # standalone test db rollbacks (db version >=100.000)
            # 100000: self.rollback_test_100000,
            # regular db rollbacks, the step that undoes version n is at n
            2: self.rollback_2,
        }

    def rollback_2(self):
        # undo 1 -> 2
        self.log_load_msg('Remove column not_scene from release_cache')
        # the view reads the column, so it goes first, each version of SickGear makes its own view if missing at start
        self.my_db.action('DROP VIEW IF EXISTS release_cache_url')
        self.remove_existing_columns('release_cache', ['not_scene'])
        self.set_db_version(1)


class MainDb(DBRollbackBase):
    def __init__(self):
        DBRollbackBase.__init__(self, 'sickbeard.db')
        self.db_versions = {
            # test db's
            100000: self.rollback_100000,
            100001: self.rollback_100001,
            100002: self.rollback_100001,
            100003: self.rollback_100003,
            100004: self.rollback_100004,
            100005: self.rollback_100005,
            100006: self.rollback_100006,
            100007: self.rollback_100007,
            100008: self.rollback_100008,
            100009: self.rollback_100009,
            100010: self.rollback_100010,
            100011: self.rollback_100011,
            100012: self.rollback_100012,
            # regular db's
            20004: self.rollback_20004,
            20005: self.rollback_20005,
            20006: self.rollback_20006,
            20007: self.rollback_20007,
            20008: self.rollback_20008,
            20009: self.rollback_20009,
            20010: self.rollback_20010,
            20011: self.rollback_20011,
            20012: self.rollback_20012,
            20013: self.rollback_20013,
            20014: self.rollback_20014,
            20015: self.rollback_20015,
            20016: self.rollback_20016,
            20017: self.rollback_20017,
            20018: self.rollback_20018,
            20019: self.rollback_20019,
            20020: self.rollback_20020,
            20021: self.rollback_20021,
        }

    def remove_20019(self):
        # undo 20018 -> 20019 of the show folder rename, keeping size profile tables and columns of a test version
        self.log_load_msg('Remove column prev_name from tv_shows')
        self.remove_existing_columns('tv_shows', ['prev_name'])

    def remove_video_codec(self):
        # undo 20017 -> 20018
        self.log_load_msg('Remove column video_codec from tv_episodes')
        self.remove_existing_columns('tv_episodes', ['video_codec'])

    def remove_download_identity(self):
        # undo 20016 -> 20017
        self.log_load_msg('Remove column puid, client, client_uid from history')
        self.remove_existing_columns('history', ['puid', 'client', 'client_uid'])

    def rollback_100012(self):
        # a test db of the size profiles on production 20021, its size profile tables and columns are kept for a
        # return to it, and the normal steps then take the db from 20021 to the version asked for
        self.log_load_msg('Switching db version number')
        self.set_db_version(20021)

    def rollback_100011(self):
        # a test db of the size profiles on a production base, its size profile tables and columns are kept for a
        # return to it, and the normal steps then take the db from its base to the version asked for
        # shortcut: the base is found by the newest production column the db has, add a check when the base moves
        self.log_load_msg('Switching db version number')
        self.set_db_version((20019, 20021)[self.my_db.has_column('character_person_map', 'image_url')])

    def rollback_100010(self):
        # a test db has the data of production 20019, and gets one step to reach its target
        target = 20016
        if 20016 <= self.rollback_version < 100000:
            target = min(self.rollback_version, 20019)
        if 20019 == target:
            # special case: switch from test to released production
            self.log_load_msg('Switching db version number')
        if 20019 > target:
            self.remove_20019()
        if 20018 > target:
            self.remove_video_codec()
        if 20017 > target:
            self.remove_download_identity()
        self.set_db_version(target)

    def rollback_100009(self):
        if 20016 <= self.rollback_version < 100000:
            # special case: switch from test to released production
            self.log_load_msg('Switching db version number')
            return self.set_db_version(20016)
        import re
        from os import scandir
        try:
            from sickgear.helpers import move_file
        except ImportError:
            # noinspection PyPep8Naming
            from sickgear.helpers import moveFile as move_file
        new_tmdb_id, old_tmdb_id = 4, 102
        cache_img_src = {'tmdb': 4, 'tvdb': 1, 'tvmaze': 3, 'imdb': 100}
        self.log_load_msg('Renaming images back')
        for _dir in (self.get_person_dir(), self.get_characters_dir()):
            for _f in scandir(_dir):  # type: DirEntry
                if not _f.is_file(follow_symlinks=False):
                    continue
                try:
                    img_src = re.search(r'^([A-Za-z]+)-', _f.name).group(1)
                except (BaseException, Exception):
                    continue
                if img_src not in cache_img_src:
                    continue
                try:
                    move_file(_f.path, os.path.join(os.path.dirname(_f.path),
                                                    re.sub('^%s-' % img_src, '%s-' % cache_img_src[img_src], _f.name)))
                except (BaseException, Exception):
                    pass

        self.log_load_msg('Changing Tmdb ids back')
        self.my_db.mass_action([
            ['UPDATE person_ids SET src = ? WHERE src = ?', [old_tmdb_id, new_tmdb_id]],
            ['UPDATE character_ids SET src = ? WHERE src = ?', [old_tmdb_id, new_tmdb_id]],
            ['CREATE TABLE IF NOT EXISTS backup_tmdb_tv_shows'
             '( show_id INTEGER primary key, indexer_id NUMERIC, indexer NUMERIC, show_name TEXT, location TEXT,'
             ' network TEXT, genre TEXT, classification TEXT, runtime NUMERIC, quality NUMERIC, airs TEXT,'
             ' status TEXT, flatten_folders NUMERIC, paused NUMERIC, startyear NUMERIC, air_by_date NUMERIC,'
             ' lang TEXT, subtitles NUMERIC, notify_list TEXT, imdb_id TEXT, last_update_indexer NUMERIC,'
             ' dvdorder NUMERIC, archive_firstmatch NUMERIC, rls_require_words TEXT, rls_ignore_words TEXT,'
             ' sports NUMERIC, anime NUMERIC, scene NUMERIC, overview TEXT, tag TEXT, prune INT,'
             ' rls_global_exclude_ignore TEXT, rls_global_exclude_require TEXT, timezone TEXT default "",'
             ' airtime NUMERIC, network_country TEXT default "", network_country_code TEXT default "",'
             ' network_id NUMERIC, network_is_stream INTEGER, src_update_timestamp INTEGER );'],
            ['REPLACE INTO backup_tmdb_tv_shows '
             '(show_id, indexer_id, indexer, show_name, location, network, genre, classification, runtime, quality,'
             ' airs, status, flatten_folders, paused, startyear, air_by_date, lang, subtitles, notify_list, imdb_id,'
             ' last_update_indexer, dvdorder, archive_firstmatch, rls_require_words, rls_ignore_words, sports, anime,'
             ' scene, overview, tag, prune, rls_global_exclude_ignore, rls_global_exclude_require, timezone, airtime,'
             ' network_country, network_country_code, network_id, network_is_stream, src_update_timestamp)'
             ' SELECT show_id, indexer_id, indexer, show_name, location, network, genre, classification, runtime,'
             ' quality, airs, status, flatten_folders, paused, startyear, air_by_date, lang, subtitles, notify_list,'
             ' imdb_id, last_update_indexer, dvdorder, archive_firstmatch, rls_require_words, rls_ignore_words,'
             ' sports, anime, scene, overview, tag, prune, rls_global_exclude_ignore, rls_global_exclude_require,'
             ' timezone, airtime, network_country, network_country_code, network_id, network_is_stream,'
             ' src_update_timestamp FROM tv_shows WHERE indexer = ?', [new_tmdb_id]],
            ['DELETE FROM tv_shows WHERE indexer = ?', [new_tmdb_id]],
            ['CREATE TABLE IF NOT EXISTS backup_tmdb_tv_episodes'
             '( episode_id INTEGER primary key, showid NUMERIC, indexerid NUMERIC, indexer NUMERIC, name TEXT,'
             ' season NUMERIC, episode NUMERIC, description TEXT, airdate NUMERIC, hasnfo NUMERIC, hastbn NUMERIC,'
             ' status NUMERIC, location TEXT, file_size NUMERIC, release_name TEXT, subtitles TEXT,'
             ' subtitles_searchcount NUMERIC, subtitles_lastsearch TIMESTAMP, is_proper NUMERIC,'
             ' scene_season NUMERIC, scene_episode NUMERIC, absolute_number NUMERIC, scene_absolute_number NUMERIC,'
             ' release_group TEXT, version NUMERIC, timezone TEXT default "", airtime NUMERIC,'
             ' runtime NUMERIC default 0, timestamp NUMERIC, network TEXT default "", network_country TEXT default "",'
             ' network_country_code TEXT default "", network_id NUMERIC, network_is_stream INTEGER );'],
            ['REPLACE INTO backup_tmdb_tv_episodes '
             '(episode_id, showid, indexerid, indexer, name, season, episode, description, airdate, hasnfo, hastbn,'
             ' status, location, file_size, release_name, subtitles, subtitles_searchcount, subtitles_lastsearch,'
             ' is_proper, scene_season, scene_episode, absolute_number, scene_absolute_number, release_group, version,'
             ' timezone, airtime, runtime, timestamp, network, network_country, network_country_code, network_id,'
             ' network_is_stream)'
             ' SELECT episode_id, showid, indexerid, indexer, name, season, episode, description, airdate, hasnfo,'
             ' hastbn, status, location, file_size, release_name, subtitles, subtitles_searchcount,'
             ' subtitles_lastsearch, is_proper, scene_season, scene_episode, absolute_number, scene_absolute_number,'
             ' release_group, version, timezone, airtime, runtime, timestamp, network, network_country,'
             ' network_country_code, network_id, network_is_stream FROM tv_episodes WHERE indexer = ?', [new_tmdb_id]],
            ['DELETE FROM tv_episodes WHERE indexer = ?', [new_tmdb_id]],
            ['CREATE TABLE IF NOT EXISTS backup_tmdb_indexer_mapping'
             '( indexer_id INTEGER, indexer NUMERIC, mindexer_id INTEGER not null, mindexer NUMERIC,'
             ' date NUMERIC default 0 not null, status INTEGER default 0 not null,'
             ' primary key (indexer_id, indexer, mindexer) );'],
            ['REPLACE INTO backup_tmdb_indexer_mapping (indexer_id, indexer, mindexer_id, mindexer, date, status)'
             ' SELECT indexer_id, indexer, mindexer_id, mindexer, date, status FROM indexer_mapping WHERE indexer = ?',
             [new_tmdb_id]],
            ['DELETE FROM indexer_mapping WHERE indexer = ?', [new_tmdb_id]],
            ['UPDATE indexer_mapping SET indexer = ? WHERE indexer = ?', [old_tmdb_id, new_tmdb_id]],
            ['UPDATE indexer_mapping SET mindexer = ? WHERE mindexer = ?', [old_tmdb_id, new_tmdb_id]],
        ])
        # Use try block, since orphaned_cast_sql doesn't exist in all old versions
        try:
            from sickgear.tv import TVShow
            self.log_load_msg('Remove orphaned cast')
            self.my_db.mass_action([['DELETE FROM castlist WHERE indexer = ?', [new_tmdb_id]],
                                    ['DELETE FROM castlist WHERE castlist.id IN (SELECT c.id FROM castlist c'
                                     ' LEFT JOIN tv_shows ON tv_shows.indexer = c.indexer'
                                     ' AND tv_shows.indexer_id = c.indexer_id'
                                     ' WHERE tv_shows.indexer_id is NULL);']] + TVShow.orphaned_cast_sql())
        except (BaseException, Exception):
            pass
        self.set_db_version(20015)

    def rollback_100008(self):
        if 20015 <= self.rollback_version < 100000:
            # special case: switch from test to released production
            self.log_load_msg('Switching db version number')
            return self.set_db_version(20015)
        self.log_load_msg('Downgrading tv_shows table')
        self.remove_column('tv_shows', ['timezone', 'airtime', 'network_country', 'network_country_code',
                                        'network_id', 'network_is_stream', 'src_update_timestamp'])
        self.log_load_msg('Downgrading tv_episodes table')
        self.remove_column('tv_episodes', ['timezone', 'airtime', 'runtime', 'timestamp', 'network', 'network_country',
                                           'network_country_code' , 'network_id', 'network_is_stream'])
        self.log_load_msg('Downgrading characters and persons table')
        cl = []
        for t in ('castlist', 'characters', 'character_ids', 'persons', 'person_ids', 'character_person_map',
                  'tv_src_switch', 'switch_ep_result', 'character_person_years'):
            cl.append(['DROP INDEX IF EXISTS idx_%s' % t])
            cl.append(['ALTER TABLE %s RENAME TO backup_%s' % (t, t)])
        for t in ('castlist', 'character_ids', 'person_ids', 'character_person', 'tv_src_switch', 'switch_ep_result',
                  'character_person_years'):
            cl.append(['DROP INDEX IF EXISTS idx_unique_%s' % t])
        cl.extend([
            ['DROP INDEX IF EXISTS idx_character_person_map_character'],
            ['DROP INDEX IF EXISTS idx_character_person_map_person'],
            ['DROP INDEX IF EXISTS idx_switch_ep_result_old'],
        ])
        if cl:
            self.my_db.mass_action(cl)
        self.set_db_version(20014)

    def rollback_100007(self):
        show_sql_result = self.my_db.select('SELECT indexer, indexer_id FROM tv_shows')
        show_count = len(show_sql_result)
        percent = int(show_count / 100)  # only update ui every 1 % progress
        msg = 'Change scene numbering: %s/%s Shows'
        self.log_load_msg(msg % (0, show_count))

        cl = []
        for cur_i, cur_show in enumerate(show_sql_result):
            if 0 == cur_i % percent:
                self.log_load_msg(msg % (cur_i, show_count))
            indexer = cur_show['indexer']
            indexer_id = cur_show['indexer_id']

            sql_result = [_ep for _ep in
                          self.my_db.select('SELECT absolute_number, episode, season, scene_episode, '
                                            'scene_season, scene_absolute_number FROM tv_episodes '
                                            'WHERE indexer = ? AND showid = ?',
                                            [indexer, indexer_id])
                          if any(_ep[col] not in ('NULL', 0, -1, None)
                                 for col in ['scene_episode', 'scene_season', 'scene_absolute_number'])]

            scene_sql_result = self.my_db.select('SELECT * FROM scene_numbering WHERE indexer = ? AND indexer_id = ?',
                                                 [indexer, indexer_id])

            cl.extend([['DELETE FROM scene_numbering WHERE indexer = ? AND indexer_id = ?', [indexer, indexer_id]],
                      ['UPDATE tv_episodes SET scene_season = NULL, scene_episode = NULL, scene_absolute_number = NULL'
                       ' WHERE indexer = ? AND showid = ?', [indexer, indexer_id]]
                       ])

            # move user scene numbers to scene_numbering
            for ep in sql_result:
                ab = ep['absolute_number']
                ab = (ab, None)[0 == ab]
                cl.append(['REPLACE INTO scene_numbering '
                           '(indexer, indexer_id, episode, season, absolute_number, '
                           'scene_episode, scene_season, scene_absolute_number) '
                           'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                           [indexer, indexer_id, ep['episode'], ep['season'], ab,
                            ep['scene_episode'], ep['scene_season'], ep['scene_absolute_number']]])

            # copy external set scene numbers to tv_episodes
            for ep in scene_sql_result:
                s_ab = ep['scene_absolute_number']
                s_ab = (s_ab, None)[0 == s_ab]
                cl.append(['UPDATE tv_episodes SET scene_episode = ?, scene_season = ?, scene_absolute_number = ? '
                           'WHERE indexer = ? AND showid = ? AND season = ? AND episode = ?',
                           [ep['scene_episode'], ep['scene_season'], s_ab,
                            indexer, indexer_id, ep['season'], ep['episode']]])

        self.log_load_msg(msg % (show_count, show_count))
        if cl:
            self.my_db.mass_action(cl)

        self.set_db_version(20014)

    def rollback_100006(self):
        if 20014 <= self.rollback_version < 100000:
            # special case: switch from test hide to released production
            self.log_load_msg('Switching db version number')
            return self.set_db_version(20014)
        if self.my_db.has_column('history', 'hide'):
            self.log_load_msg('Removing hide column from history table')

            self.my_db.mass_action([
                ['CREATE TABLE IF NOT EXISTS history_hide_backup (action NUMERIC, date NUMERIC, showid NUMERIC,'
                 ' season NUMERIC, episode NUMERIC, quality NUMERIC, resource TEXT, provider TEXT, version NUMERIC,'
                 ' indexer NUMERIC, hide NUMERIC DEFAULT "0")'],
                ['REPLACE INTO history_hide_backup (action, date, showid, season, episode, quality, resource,'
                 ' provider, version, indexer, hide) SELECT action, date, showid, season, episode, quality, resource,'
                 ' provider, version, indexer, hide FROM history']
            ])
            self.remove_column('history', 'hide')
        self.set_db_version(20013)

    def rollback_100005(self):
        if self.my_db.has_table('blocklist'):
            self.log_load_msg('Renaming allow/block list tables')

            # simply renames two tables as they were
            for old, new in (('block', 'black'), ('allow', 'white')):
                # noinspection SqlResolve
                self.my_db.mass_action([
                    ['ALTER TABLE %slist RENAME TO tmp_%slist' % (old, new)],
                    ['CREATE TABLE %slist (show_id INTEGER, range TEXT, keyword TEXT, indexer NUMERIC)' % new],
                    ['INSERT INTO %slist(show_id, range, keyword, indexer)'
                     ' SELECT show_id, range, keyword, indexer FROM tmp_%slist' % (new, new)],
                    ['DROP TABLE tmp_%slist' % new]
                ])

            self.set_db_version(20012)

    def rollback_100004(self):
        if 20012 <= self.rollback_version < 100000:
            # special case: switch from test exclude to released production
            self.log_load_msg('Switching db version number')
            return self.set_db_version(20012)
        self.log_load_msg('Downgrading tv_shows table')
        self.my_db.mass_action([
             ['CREATE TABLE IF NOT EXISTS tv_shows_exclude_backup (show_id INTEGER PRIMARY KEY, indexer NUMERIC, '
              'rls_global_exclude_ignore TEXT, rls_global_exclude_require TEXT)'],
             ['REPLACE INTO tv_shows_exclude_backup (show_id, indexer, rls_global_exclude_ignore, '
              'rls_global_exclude_require) SELECT show_id, indexer, rls_global_exclude_ignore, '
              'rls_global_exclude_require FROM tv_shows WHERE tv_shows.rls_global_exclude_ignore <> "" '
              'OR tv_shows.rls_global_exclude_require <> ""']
            ])
        self.remove_column('tv_shows', 'rls_global_exclude_ignore')
        self.remove_column('tv_shows', 'rls_global_exclude_require')
        if self.my_db.has_flag('ignore_require_cleaned'):
            self.my_db.remove_flag('ignore_require_cleaned')

        self.set_db_version(20011)

    def rollback_100003(self):
        self.remove_column('tv_shows', 'prune')

        self.set_db_version(20009)

    def rollback_100001(self):
        self.remove_table('tv_episodes_watched')

        self.set_db_version(20008)

    # standalone test db rollbacks (always rollback to a production db)
    def rollback_100000(self):
        if 20011 <= self.rollback_version < 100000:
            # special case: switch from test coreid to released production
            self.log_load_msg('Switching db version number')
            return self.set_db_version(20011)
        ImageRollback().downgrade_old_naming()

        self.log_load_msg('Downgrading tv_episodes table')
        self.remove_index('tv_episodes', 'idx_tv_episodes_unique')
        self.remove_index('tv_episodes', 'idx_tv_episodes_showid_airdate')
        # noinspection SqlResolve
        self.my_db.mass_action([['CREATE TABLE backup_tv_episodes (episode_id INTEGER PRIMARY KEY, showid NUMERIC, '
                                 'indexerid NUMERIC, indexer NUMERIC, name TEXT, season NUMERIC, episode NUMERIC, '
                                 'description TEXT, airdate NUMERIC, hasnfo NUMERIC, hastbn NUMERIC, status NUMERIC, '
                                 'location TEXT, file_size NUMERIC, release_name TEXT, subtitles TEXT, '
                                 'subtitles_searchcount NUMERIC, subtitles_lastsearch TIMESTAMP, is_proper NUMERIC, '
                                 'scene_season NUMERIC, scene_episode NUMERIC, absolute_number NUMERIC, '
                                 'scene_absolute_number NUMERIC, release_group TEXT, version NUMERIC)'],
                                ['REPLACE INTO backup_tv_episodes (episode_id, showid, indexerid, indexer, name, '
                                 'season, episode, description, airdate, hasnfo, hastbn, status, location, file_size, '
                                 'release_name, subtitles, subtitles_searchcount, subtitles_lastsearch, is_proper, '
                                 'scene_season, scene_episode, absolute_number, scene_absolute_number, release_group, '
                                 'version) SELECT episode_id, showid, indexerid, indexer, name, season, episode, '
                                 'description, airdate, hasnfo, hastbn, status, location, file_size, release_name, '
                                 'subtitles, subtitles_searchcount, subtitles_lastsearch, is_proper, scene_season, '
                                 'scene_episode, absolute_number, scene_absolute_number, release_group, version '
                                 'FROM tv_episodes WHERE indexer NOT IN (1,2)'],
                                ['DELETE FROM tv_episodes WHERE indexer NOT IN (1,2)']
                                ])
        self.my_db.action('CREATE INDEX idx_tv_episodes_showid_airdate ON tv_episodes(showid,airdate)')
        self.my_db.action('CREATE INDEX idx_showid ON tv_episodes (showid)')

        self.log_load_msg('Downgrading tv_shows table')
        self.remove_index('tv_shows', 'idx_indexer_id')
        # noinspection SqlResolve
        self.my_db.mass_action([['CREATE TABLE backup_tv_shows (show_id INTEGER PRIMARY KEY, indexer_id NUMERIC, '
                                 'indexer NUMERIC, show_name TEXT, location TEXT, network TEXT, genre TEXT, '
                                 'classification TEXT, runtime NUMERIC, quality NUMERIC, airs TEXT, status TEXT, '
                                 'flatten_folders NUMERIC, paused NUMERIC, startyear NUMERIC, air_by_date NUMERIC, '
                                 'lang TEXT, subtitles NUMERIC, notify_list TEXT, imdb_id TEXT, '
                                 'last_update_indexer NUMERIC, dvdorder NUMERIC, archive_firstmatch NUMERIC, '
                                 'rls_require_words TEXT, rls_ignore_words TEXT, sports NUMERIC, anime NUMERIC, '
                                 'scene NUMERIC, overview TEXT, tag TEXT, prune INT DEFAULT 0)'],
                                ['REPLACE INTO backup_tv_shows (show_id, indexer_id, indexer, show_name, location, '
                                 'network, genre, classification, runtime, quality, airs, status, flatten_folders, '
                                 'paused, startyear, air_by_date, lang, subtitles, notify_list, imdb_id, '
                                 'last_update_indexer, dvdorder, archive_firstmatch, rls_require_words, '
                                 'rls_ignore_words, sports, anime, scene, overview, tag, prune)'
                                 ' SELECT show_id, indexer_id, '
                                 'indexer, show_name, location, network, genre, classification, runtime, quality, '
                                 'airs, status, flatten_folders, paused, startyear, air_by_date, lang, subtitles, '
                                 'notify_list, imdb_id, last_update_indexer, dvdorder, archive_firstmatch, '
                                 'rls_require_words, rls_ignore_words, sports, anime, scene, overview, tag, prune '
                                 'FROM tv_shows WHERE indexer NOT IN (1,2)'],
                                ['DELETE FROM tv_shows WHERE indexer NOT IN (1,2)']
                                ])
        self.my_db.action('CREATE UNIQUE INDEX idx_indexer_id ON tv_shows (indexer_id)')

        self.log_load_msg('Downgrading imdb_info table')
        self.remove_index('imdb_info', 'idx_id_indexer_imdb_info')
        # noinspection SqlResolve
        self.my_db.mass_action([['ALTER TABLE imdb_info RENAME TO backup_imdb_info'],
                                ['CREATE TABLE imdb_info (indexer_id INTEGER PRIMARY KEY, imdb_id TEXT, '
                                 'title TEXT, year NUMERIC, akas TEXT, runtimes NUMERIC, genres TEXT, '
                                 'countries TEXT, country_codes TEXT, certificates TEXT, rating TEXT, '
                                 'votes INTEGER, last_update NUMERIC)'],
                                ['REPLACE INTO imdb_info (indexer_id, imdb_id, title, year, akas, runtimes, genres, '
                                 'countries, country_codes, certificates, rating, votes, last_update) '
                                 'SELECT indexer_id, imdb_id, title, year, akas, runtimes, genres, '
                                 'countries, country_codes, certificates, rating, votes, last_update '
                                 'FROM backup_imdb_info WHERE indexer IN (1,2)'],
                                ['DELETE FROM backup_imdb_info WHERE indexer IN (1,2)']])

        self.log_load_msg('Downgrading blacklist table')
        self.remove_index('blacklist', 'idx_id_indexer_blacklist')
        # noinspection SqlResolve
        self.my_db.mass_action([['ALTER TABLE blacklist RENAME TO backup_blacklist'],
                                ['CREATE TABLE blacklist (show_id INTEGER, range TEXT, keyword TEXT)'],
                                ['REPLACE INTO blacklist (show_id, range, keyword) '
                                 'SELECT show_id, range, keyword FROM backup_blacklist '
                                 'WHERE indexer IN (1,2)'],
                                ['DELETE FROM backup_blacklist WHERE indexer IN (1,2)']
                                ])

        self.log_load_msg('Downgrading whitelist table')
        self.remove_index('whitelist', 'idx_id_indexer_whitelist')
        # noinspection SqlResolve
        self.my_db.mass_action([['ALTER TABLE whitelist RENAME TO backup_whitelist'],
                                ['CREATE TABLE whitelist (show_id INTEGER, range TEXT, keyword TEXT)'],
                                ['REPLACE INTO whitelist (show_id, range, keyword) '
                                 'SELECT show_id, range, keyword FROM backup_whitelist '
                                 'WHERE indexer IN (1,2)'],
                                ['DELETE FROM backup_whitelist WHERE indexer IN (1,2)']
                                ])

        self.log_load_msg('Downgrading scene_exceptions table')
        self.remove_index('scene_exceptions', 'idx_id_indexer_scene_exceptions')
        # noinspection SqlResolve
        self.my_db.mass_action([['ALTER TABLE scene_exceptions RENAME TO backup_scene_exceptions'],
                                ['CREATE TABLE scene_exceptions (exception_id INTEGER PRIMARY KEY, '
                                 'indexer_id INTEGER KEY, show_name TEXT, season NUMERIC, custom NUMERIC)'],
                                ['REPLACE INTO scene_exceptions (exception_id , indexer_id, show_name, season, '
                                 'custom) SELECT exception_id , indexer_id, show_name, season, '
                                 'custom FROM backup_scene_exceptions WHERE indexer IN (1,2)'],
                                ['DELETE FROM backup_scene_exceptions WHERE indexer IN (1,2)']
                                ])

        self.log_load_msg('Downgrading scene_numbering table')
        # noinspection SqlResolve
        self.my_db.mass_action([['ALTER TABLE scene_numbering RENAME TO tmp_scene_numbering'],
                                ['CREATE TABLE scene_numbering (indexer TEXT, indexer_id INTEGER, season INTEGER, '
                                 'episode INTEGER, scene_season INTEGER, scene_episode INTEGER, '
                                 'absolute_number NUMERIC, scene_absolute_number NUMERIC, '
                                 'PRIMARY KEY (indexer_id,season,episode))'],
                                ['REPLACE INTO scene_numbering (indexer, indexer_id, season, episode, '
                                 'scene_season, scene_episode, absolute_number, scene_absolute_number) '
                                 'SELECT indexer, indexer_id, season, episode, '
                                 'scene_season, scene_episode, absolute_number, scene_absolute_number '
                                 'FROM tmp_scene_numbering'],
                                ['DROP TABLE tmp_scene_numbering']
                                ])

        self.log_load_msg('Downgrading history table')
        self.remove_index('history', 'idx_id_indexer_history')
        # noinspection SqlResolve
        self.my_db.mass_action([['ALTER TABLE history RENAME TO backup_history'],
                                ['CREATE TABLE history (action NUMERIC, date NUMERIC, showid NUMERIC, season NUMERIC, '
                                 'episode NUMERIC, quality NUMERIC, resource TEXT, provider TEXT, version NUMERIC)'],
                                ['REPLACE INTO history (action, date, showid, season, episode, quality, '
                                 'resource, provider, version) SELECT action, date, showid, season, episode, quality, '
                                 'resource, provider, version FROM backup_history WHERE indexer IN (0,1,2)'],
                                ['DELETE FROM backup_history WHERE indexer IN (0,1,2)']
                                ])

        self.set_db_version(20010)

    def rollback_20021(self):
        # undo 20020 -> 20021, the per-actor character photos
        self.log_load_msg('Remove column image_url from character_person_map')
        self.remove_existing_columns('character_person_map', ['image_url'])
        self.set_db_version(20020)

    def rollback_20020(self):
        # undo 20019 -> 20020 of a test version, its size profile tables and columns are kept for a return to it
        self.set_db_version(20019)

    def rollback_20019(self):
        self.remove_20019()
        self.set_db_version(20018)

    def rollback_20018(self):
        self.remove_video_codec()
        self.set_db_version(20017)

    def rollback_20017(self):
        # also removes what a db of the old combined version 20017 can hold
        self.remove_20019()
        self.remove_video_codec()
        self.remove_download_identity()
        self.set_db_version(20016)

    def rollback_20016(self):
        # this is the same as test version 100009, so simply call that
        self.rollback_100009()

    def rollback_20015(self):
        # this is the same as test version 100008, so simply call that
        self.rollback_100008()

    def rollback_20014(self):
        # this is the same as test version 100006, so simply call that
        self.rollback_100006()

    def rollback_20013(self):
        # this is the same as test version 100005, so simply call that
        self.rollback_100005()

    def rollback_20012(self):
        # this is the same as test version 100004, so simply call that
        self.rollback_100004()

    def rollback_20011(self):
        # this is the same as test version 100000, so simply call that
        self.rollback_100000()

    # regular db rollbacks
    def rollback_20010(self):
        self.remove_column('tv_shows', 'prune')

        self.set_db_version(20009)

    def rollback_20009(self):
        self.remove_table('tv_episodes_watched')

        self.set_db_version(20008)

    def rollback_20008(self):
        self.remove_table('webdl_types')

        self.set_db_version(20007)

    def rollback_20007(self):
        # watched_state moved to 20009 and this now a version rollback
        self.set_db_version(20006)

    def rollback_20006(self):
        self.remove_index('tv_episodes', 'idx_tv_ep_ids')

        # noinspection SqlResolve
        sql_result = self.my_db.select('SELECT rowid, quality FROM history WHERE action LIKE "%%%02d"' %
                                       common.SNATCHED_PROPER)

        cl = []
        for s in sql_result:
            cl.append(['UPDATE history SET action = ? WHERE rowid = ?',
                       [common.Quality.composite_status(common.SNATCHED, int(s['quality'])), s['rowid']]])
        if cl:
            self.my_db.mass_action(cl)

        self.remove_table('flags')
        self.set_db_version(20005)

    def rollback_20005(self):
        self.remove_table('tv_shows_not_found')
        self.set_db_version(20004)

    def rollback_20004(self):
        if self.my_db.has_table('indexer_mapping'):
            self.my_db.mass_action([
                ['ALTER TABLE'
                 + ' indexer_mapping RENAME TO tmp_indexer_mapping'],
                ['CREATE TABLE'
                 + ' indexer_mapping (indexer_id INTEGER, indexer NUMERIC, mindexer_id INTEGER,'
                 + ' mindexer NUMERIC, PRIMARY KEY (indexer_id, indexer))'],
                ['DELETE FROM'
                 + ' tmp_indexer_mapping WHERE mindexer NOT IN (1,2)'],
                ['INSERT OR REPLACE INTO'
                 + ' indexer_mapping SELECT indexer_id, indexer, mindexer_id, mindexer FROM tmp_indexer_mapping'],
                ['DROP TABLE'
                 + ' tmp_indexer_mapping']
            ])

        if self.my_db.has_column('info', 'last_run_backlog'):
            self.my_db.mass_action([
                ['ALTER TABLE'
                 + ' info RENAME TO tmp_info'],
                ['CREATE TABLE'
                 + ' info (last_backlog NUMERIC, last_indexer NUMERIC, last_proper_search NUMERIC)'],
                ['INSERT OR REPLACE INTO'
                 + ' info SELECT last_backlog, last_indexer, last_proper_search FROM tmp_info'],
                ['DROP TABLE'
                 + ' tmp_info']
            ])

        my_cache_db = db.DBConnection('cache.db')
        if 0 == my_cache_db.check_db_version():
            from sickgear.databases import cache_db
            db.upgrade_database(my_cache_db, cache_db.InitialSchema)

        if self.my_db.has_table('scene_exceptions'):
            sql_result = self.my_db.action('SELECT *' + ' FROM scene_exceptions')
            cs = []
            for cur_result in sql_result:
                cs.append(
                    ['INSERT OR REPLACE INTO'
                     + ' scene_exceptions (exception_id, indexer_id, show_name, season, custom)'
                     + ' VALUES (?,?,?,?,?)', [
                        cur_result['exception_id'], cur_result['indexer_id'],
                        cur_result['show_name'], cur_result['season'], cur_result['custom']]])

            if 0 < len(cs):
                my_cache_db.mass_action(cs)

            self.remove_table('scene_exceptions')

        self.remove_table('scene_exceptions_refresh')

        self.set_db_version(20003)
