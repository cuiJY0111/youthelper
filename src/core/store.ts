/** 本地配置：账号、令牌等。口令与令牌不落明文（桌面端由系统钥匙串加密）。 */

export interface ConfigData {
  base_url: string;
  account: string;
  password: string;
  authorization: string;
  student_id: any;
  name: string;
  remember_password: boolean;
  last_login: number;
}

export const DEFAULT_CONFIG: ConfigData = {
  base_url: 'https://youti99.com',
  account: '',
  password: '',
  authorization: '',
  student_id: null,
  name: '',
  remember_password: false,
  last_login: 0,
};

export interface ConfigStore {
  read(): Promise<ConfigData>;
  write(data: Partial<ConfigData>): Promise<void>;
  clear(): Promise<void>;
}

export function memoryStore(initial?: Partial<ConfigData>): ConfigStore {
  let data: ConfigData = Object.assign({}, DEFAULT_CONFIG, initial || {});
  return {
    async read() {
      return Object.assign({}, data);
    },
    async write(patch: Partial<ConfigData>) {
      data = Object.assign({}, data, patch || {});
    },
    async clear() {
      data = Object.assign({}, DEFAULT_CONFIG);
    },
  };
}

/** 浏览器/安卓版：放 localStorage。 */
export function localStore(key = 'yh-config'): ConfigStore {
  return {
    async read() {
      let raw = '';
      try {
        raw = localStorage.getItem(key) || '';
      } catch (e) {
        raw = '';
      }
      let parsed: any = {};
      try {
        parsed = raw ? JSON.parse(raw) : {};
      } catch (e) {
        parsed = {};
      }
      return Object.assign({}, DEFAULT_CONFIG, parsed);
    },
    async write(patch: Partial<ConfigData>) {
      const cur = await this.read();
      const next = Object.assign({}, cur, patch || {});
      try {
        localStorage.setItem(key, JSON.stringify(next));
      } catch (e) {
        /* 忽略 */
      }
    },
    async clear() {
      try {
        localStorage.removeItem(key);
      } catch (e) {
        /* 忽略 */
      }
    },
  };
}
