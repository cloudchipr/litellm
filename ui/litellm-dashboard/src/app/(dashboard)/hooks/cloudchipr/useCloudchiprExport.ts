import { getProxyBaseUrl, getGlobalLitellmHeaderName } from "@/components/networking";
import { useMutation } from "@tanstack/react-query";

interface ExportParams {
  operation?: string;
  limit?: number;
  start_time_utc?: string;
  end_time_utc?: string;
}

interface ExportResponse {
  [key: string]: any;
}

const performCloudchiprExport = async (accessToken: string, params: ExportParams = {}): Promise<ExportResponse> => {
  const proxyBaseUrl = getProxyBaseUrl();
  const url = proxyBaseUrl ? `${proxyBaseUrl}/cloudchipr/export` : `/cloudchipr/export`;

  const response = await fetch(url, {
    method: "POST",
    headers: {
      [getGlobalLitellmHeaderName()]: `Bearer ${accessToken}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      operation: params.operation ?? "replace_hourly",
      ...(params.limit !== undefined && { limit: params.limit }),
      ...(params.start_time_utc && { start_time_utc: params.start_time_utc }),
      ...(params.end_time_utc && { end_time_utc: params.end_time_utc }),
    }),
  });

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}));
    const errorMessage =
      errorData?.error?.message || errorData?.message || errorData?.detail || "Failed to export data";
    throw new Error(errorMessage);
  }

  const data = await response.json();
  return data;
};

export const useCloudchiprExport = (accessToken: string) => {
  return useMutation<ExportResponse, Error, ExportParams>({
    mutationFn: async (params: ExportParams = {}) => {
      if (!accessToken) {
        throw new Error("Access token is required");
      }
      return await performCloudchiprExport(accessToken, params);
    },
  });
};
