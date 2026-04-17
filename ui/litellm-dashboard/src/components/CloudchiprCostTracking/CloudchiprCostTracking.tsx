import { useCloudchiprSettings } from "@/app/(dashboard)/hooks/cloudchipr/useCloudchiprSettings";
import useAuthorized from "@/app/(dashboard)/hooks/useAuthorized";
import { Card, Typography } from "antd";
import CloudchiprEmptyPlaceholder from "./CloudchiprEmptyPlaceholder";
import { useState } from "react";
import CloudchiprCreationModal from "./CloudchiprCreateModal";
import { useQueryClient } from "@tanstack/react-query";
import { createQueryKeys } from "@/app/(dashboard)/hooks/common/queryKeysFactory";
import { CloudchiprIntegrationSettings } from "./CloudchiprIntegrationSettings";

export default function CloudchiprCostTracking() {
  const { accessToken } = useAuthorized();
  const { data: settings, isLoading, error } = useCloudchiprSettings(accessToken);
  const queryClient = useQueryClient();
  const cloudchiprSettingsKeys = createQueryKeys("cloudchiprSettings");

  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);

  const handleCreateModalOk = async () => {
    setIsCreateModalOpen(false);
    await queryClient.invalidateQueries({ queryKey: cloudchiprSettingsKeys.list({}) });
  };

  const handleCreateModalCancel = () => {
    setIsCreateModalOpen(false);
  };

  if (isLoading) {
    return (
      <Card>
        <Typography.Text>Loading Cloudchipr settings...</Typography.Text>
      </Card>
    );
  }

  if (error) {
    return (
      <Card>
        <Typography.Text className="text-red-600">
          Error loading Cloudchipr settings: {error instanceof Error ? error.message : String(error)}
        </Typography.Text>
      </Card>
    );
  }

  if (!settings) {
    return (
      <>
        <CloudchiprEmptyPlaceholder startCreation={() => setIsCreateModalOpen(true)} />
        <CloudchiprCreationModal
          open={isCreateModalOpen}
          onOk={handleCreateModalOk}
          onCancel={handleCreateModalCancel}
        />
      </>
    );
  }

  return (
    <>
      <CloudchiprIntegrationSettings settings={settings} onSettingsUpdated={handleCreateModalOk} />
    </>
  );
}
