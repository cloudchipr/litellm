import { getGlobalLitellmHeaderName, getProxyBaseUrl } from "@/components/networking";
import { useMutation, useQuery } from "@tanstack/react-query";
import { createQueryKeys } from "../common/queryKeysFactory";

const cloudchiprBackfillKeys = createQueryKeys("cloudchiprBackfill");

export interface BackfillStartParams {
  start_date?: string;
  end_date?: string;
}

export interface BackfillStartResponse {
  message: string;
  job_id: string;
  already_running: boolean;
}

export interface BackfillError {
  date: string;
  error: string;
}

export interface BackfillStatus {
  status: string;
  job_id?: string | null;
  start_date?: string | null;
  end_date?: string | null;
  current_date?: string | null;
  total_days: number;
  days_done: number;
  started_at?: string | null;
  completed_at?: string | null;
  errors: BackfillError[];
  last_backfill_completed_at?: string | null;
  last_backfill_through_date?: string | null;
}

const extractErrorMessage = async (response: Response, fallback: string): Promise<string> => {
  try {
    const data = await response.json();
    if (typeof data === "object" && data !== null) {
      return (
        data?.error?.message ||
        data?.error ||
        data?.message ||
        data?.detail ||
        (typeof data?.error === "string" ? data.error : fallback)
      );
    }
    if (typeof data === "string") {
      return data;
    }
  } catch {
    return response.statusText || fallback;
  }
  return fallback;
};

const startBackfill = async (
  accessToken: string,
  params: BackfillStartParams,
): Promise<BackfillStartResponse> => {
  const proxyBaseUrl = getProxyBaseUrl();
  const url = proxyBaseUrl ? `${proxyBaseUrl}/cloudchipr/backfill` : `/cloudchipr/backfill`;

  const response = await fetch(url, {
    method: "POST",
    headers: {
      [getGlobalLitellmHeaderName()]: `Bearer ${accessToken}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      ...(params.start_date && { start_date: params.start_date }),
      ...(params.end_date && { end_date: params.end_date }),
    }),
  });

  if (!response.ok) {
    throw new Error(await extractErrorMessage(response, "Failed to start Cloudchipr backfill"));
  }

  return (await response.json()) as BackfillStartResponse;
};

const getBackfillStatus = async (accessToken: string): Promise<BackfillStatus> => {
  const proxyBaseUrl = getProxyBaseUrl();
  const url = proxyBaseUrl
    ? `${proxyBaseUrl}/cloudchipr/backfill/status`
    : `/cloudchipr/backfill/status`;

  const response = await fetch(url, {
    method: "GET",
    headers: {
      [getGlobalLitellmHeaderName()]: `Bearer ${accessToken}`,
      "Content-Type": "application/json",
    },
  });

  if (!response.ok) {
    throw new Error(
      await extractErrorMessage(response, "Failed to fetch Cloudchipr backfill status"),
    );
  }

  return (await response.json()) as BackfillStatus;
};

export const useStartCloudchiprBackfill = (accessToken: string) => {
  return useMutation<BackfillStartResponse, Error, BackfillStartParams>({
    mutationFn: async (params: BackfillStartParams = {}) => {
      if (!accessToken) {
        throw new Error("Access token is required");
      }
      return await startBackfill(accessToken, params);
    },
  });
};

export const useCloudchiprBackfillStatus = (accessToken: string, enabled: boolean = true) => {
  return useQuery<BackfillStatus>({
    queryKey: cloudchiprBackfillKeys.list({}),
    queryFn: async () => await getBackfillStatus(accessToken),
    enabled: enabled && !!accessToken,
    refetchInterval: (query) => (query.state.data?.status === "running" ? 3000 : false),
    refetchIntervalInBackground: false,
  });
};
