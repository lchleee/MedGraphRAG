// 请求响应参数（不包含 data）
// 与后端 app/utils/responses.py 的统一结构保持一致
export interface Result {
  success: boolean;
  code: string;
  message: string;
  traceId: string;
}

// 请求响应参数（包含 data）
export interface ResultData<T = any> extends Result {
  data: T;
}

// 文件上传模块
export namespace Upload {
  export interface ResFileUrl {
    fileUrl: string;
  }
}
