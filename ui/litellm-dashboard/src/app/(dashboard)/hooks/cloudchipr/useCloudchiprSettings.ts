import { CloudchiprSettings } from "@/components/CloudchiprCostTracking/types";
import { getProxyBaseUrl, getGlobalLitellmHeaderName } from "@/components/networking";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createQueryKeys } from "../common/queryKeysFactory";

const cloudchiprSettingsKeys = createQueryKeys("cloudchiprSettings");

const getCloudchiprSettings = async (accessToken: string): Promise<CloudchiprSettings | null> => {
  const proxyBaseUrl = getProxyBaseUrl();
  const url = proxyBaseUrl ? `${proxyBaseUrl}/cloudchipr/settings` : `/cloudchipr/settings`;

  const response = await fetch(url, {
    method: "GET",
    headers: {
      [getGlobalLitellmHeaderName()]: `Bearer ${accessToken}`,
      "Content-Type": "application/json",
    },
  });

  if (!response.ok) {
    let errorMessage = "Failed to fetch Cloudchipr settings";
    try {
      const errorData = await response.json();
      if (typeof errorData === "object" && errorData !== null) {
        errorMessage =
          errorData?.error?.message ||
          errorData?.error ||
          errorData?.message ||
          errorData?.detail ||
          (typeof errorData?.error === "string" ? errorData.error : errorMessage);
      } else if (typeof errorData === "string") {
        errorMessage = errorData;
      }
    } catch {
      errorMessage = response.statusText || errorMessage;
    }
    throw new Error(errorMessage);
  }

  const data = await response.json();

  if (!data || (!data.api_key_masked && !data.connection_id)) {
    return null;
  }

  return data;
};

export const useCloudchiprSettings = (accessToken: string) => {
  return useQuery<CloudchiprSettings | null>({
    queryKey: cloudchiprSettingsKeys.list({}),
    queryFn: async () => await getCloudchiprSettings(accessToken),
    enabled: !!accessToken,
    staleTime: 60 * 60 * 1000,
    gcTime: 60 * 60 * 1000,
  });
};

interface UpdateParams {
  connection_id?: string;
  timezone?: string;
  api_key?: string;
}

interface UpdateResponse {
  message: string;
  status: string;
}

interface DeleteResponse {
  message: string;
  status: string;
}

const updateCloudchiprSettings = async (accessToken: string, params: UpdateParams): Promise<UpdateResponse> => {
  const proxyBaseUrl = getProxyBaseUrl();
  const url = proxyBaseUrl ? `${proxyBaseUrl}/cloudchipr/settings` : `/cloudchipr/settings`;

  const response = await fetch(url, {
    method: "PUT",
    headers: {
      [getGlobalLitellmHeaderName()]: `Bearer ${accessToken}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      ...(params.connection_id && { connection_id: params.connection_id }),
      ...(params.timezone && { timezone: params.timezone }),
      ...(params.api_key && { api_key: params.api_key }),
    }),
  });

  if (!response.ok) {
    let errorMessage = "Failed to update Cloudchipr settings";
    try {
      const errorData = await response.json();
      if (typeof errorData === "object" && errorData !== null) {
        errorMessage =
          errorData?.error?.message ||
          errorData?.error ||
          errorData?.message ||
          errorData?.detail ||
          (typeof errorData?.error === "string" ? errorData.error : errorMessage);
      } else if (typeof errorData === "string") {
        errorMessage = errorData;
      }
    } catch {
      errorMessage = response.statusText || errorMessage;
    }
    throw new Error(errorMessage);
  }

  const data = await response.json();
  return data;
};

export const useCloudchiprUpdateSettings = (accessToken: string) => {
  const queryClient = useQueryClient();

  return useMutation<UpdateResponse, Error, UpdateParams>({
    mutationFn: async (params: UpdateParams) => {
      if (!accessToken) {
        throw new Error("Access token is required");
      }
      return await updateCloudchiprSettings(accessToken, params);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: cloudchiprSettingsKeys.list({}) });
    },
  });
};

const deleteCloudchiprSettings = async (accessToken: string): Promise<DeleteResponse> => {
  const proxyBaseUrl = getProxyBaseUrl();
  const url = proxyBaseUrl ? `${proxyBaseUrl}/cloudchipr/delete` : `/cloudchipr/delete`;

  const response = await fetch(url, {
    method: "DELETE",
    headers: {
      [getGlobalLitellmHeaderName()]: `Bearer ${accessToken}`,
      "Content-Type": "application/json",
    },
  });

  if (!response.ok) {
    let errorMessage = "Failed to delete Cloudchipr settings";
    try {
      const errorData = await response.json();
      if (typeof errorData === "object" && errorData !== null) {
        errorMessage =
          errorData?.error?.message ||
          errorData?.error ||
          errorData?.message ||
          errorData?.detail ||
          (typeof errorData?.error === "string" ? errorData.error : errorMessage);
      } else if (typeof errorData === "string") {
        errorMessage = errorData;
      }
    } catch {
      errorMessage = response.statusText || errorMessage;
    }
    throw new Error(errorMessage);
  }

  const data = await response.json();
  return data;
};

export const useCloudchiprDeleteSettings = (accessToken: string) => {
  const queryClient = useQueryClient();

  return useMutation<DeleteResponse, Error, void>({
    mutationFn: async () => {
      if (!accessToken) {
        throw new Error("Access token is required");
      }
      return await deleteCloudchiprSettings(accessToken);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: cloudchiprSettingsKeys.list({}) });
    },
  });
};
