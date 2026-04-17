import { useCloudchiprDryRun } from "@/app/(dashboard)/hooks/cloudchipr/useCloudchiprDryRun";
import { useCloudchiprExport } from "@/app/(dashboard)/hooks/cloudchipr/useCloudchiprExport";
import { useCloudchiprDeleteSettings } from "@/app/(dashboard)/hooks/cloudchipr/useCloudchiprSettings";
import useAuthorized from "@/app/(dashboard)/hooks/useAuthorized";
import DeleteResourceModal from "@/components/common_components/DeleteResourceModal";
import { Alert, Button, Card, Descriptions, Divider, Popconfirm, Tag } from "antd";
import MessageManager from "@/components/molecules/message_manager";
import { CheckCircle, Edit, Play, Trash2, Upload } from "lucide-react";
import { useState } from "react";
import CloudchiprUpdateModal from "./CloudchiprUpdateModal";
import { CloudchiprSettings } from "./types";

interface CloudchiprIntegrationSettingsProps {
  settings: CloudchiprSettings;
  onSettingsUpdated: () => void;
}

export function CloudchiprIntegrationSettings({ settings, onSettingsUpdated }: CloudchiprIntegrationSettingsProps) {
  const { accessToken } = useAuthorized();
  const [isEditModalOpen, setIsEditModalOpen] = useState(false);
  const [isDeleteModalOpen, setIsDeleteModalOpen] = useState(false);

  const dryRunMutation = useCloudchiprDryRun(accessToken || "");
  const exportMutation = useCloudchiprExport(accessToken || "");
  const deleteMutation = useCloudchiprDeleteSettings(accessToken || "");

  const handleDryRun = () => {
    if (!accessToken) return;

    dryRunMutation.mutate(
      { limit: 10 },
      {
        onSuccess: () => {
          MessageManager.success("Dry run completed successfully");
        },
        onError: (error) => {
          MessageManager.error(error?.message || "Failed to perform dry run");
        },
      },
    );
  };

  const dryRunResult = dryRunMutation.data ? JSON.stringify(dryRunMutation.data, null, 2) : null;

  const handleExport = () => {
    if (!accessToken) return;

    exportMutation.mutate(
      { operation: "replace_hourly" },
      {
        onSuccess: () => {
          MessageManager.success("Data successfully exported to Cloudchipr");
        },
        onError: (error) => {
          MessageManager.error(error?.message || "Failed to export data");
        },
      },
    );
  };

  const handleEdit = () => {
    setIsEditModalOpen(true);
  };

  const handleEditModalOk = async () => {
    setIsEditModalOpen(false);
    onSettingsUpdated();
  };

  const handleEditModalCancel = () => {
    setIsEditModalOpen(false);
  };

  const handleDeleteClick = () => {
    setIsDeleteModalOpen(true);
  };

  const handleDeleteConfirm = () => {
    if (!accessToken) return;

    deleteMutation.mutate(undefined, {
      onSuccess: () => {
        MessageManager.success("Cloudchipr integration deleted successfully");
        setIsDeleteModalOpen(false);
        onSettingsUpdated();
      },
      onError: (error) => {
        MessageManager.error(error?.message || "Failed to delete Cloudchipr integration");
      },
    });
  };

  const handleDeleteCancel = () => {
    setIsDeleteModalOpen(false);
  };

  return (
    <>
      <div className="space-y-6 w-full max-w-4xl mx-auto">
        <Card
          title={
            <div className="flex items-center gap-2">
              <span className="text-lg font-semibold">Cloudchipr Configuration</span>
              <Tag color="success" className="ml-2 capitalize">
                {settings.status || "Active"}
              </Tag>
            </div>
          }
          extra={
            <div className="flex gap-2">
              <Button icon={<Edit size={16} />} onClick={handleEdit} className="flex items-center gap-2">
                Edit
              </Button>
              <Button
                danger
                icon={<Trash2 size={16} />}
                onClick={handleDeleteClick}
                className="flex items-center gap-2"
              >
                Delete
              </Button>
            </div>
          }
          className="shadow-sm"
        >
          <Descriptions
            bordered
            column={{
              xxl: 1,
              xl: 1,
              lg: 1,
              md: 1,
              sm: 1,
              xs: 1,
            }}
          >
            <Descriptions.Item label="API Key (Redacted)">
              <span className="font-mono text-gray-600">
                {settings.api_key_masked || <span className="text-gray-400 italic">Not configured</span>}
              </span>
            </Descriptions.Item>
            <Descriptions.Item label="Connection ID">
              <span className="font-mono text-gray-600">
                {settings.connection_id || <span className="text-gray-400 italic">Not configured</span>}
              </span>
            </Descriptions.Item>
            <Descriptions.Item label="Timezone">
              {settings.timezone || <span className="text-gray-400 italic">Default (UTC)</span>}
            </Descriptions.Item>
          </Descriptions>

          <Divider orientation="left" className="text-gray-500">
            Actions
          </Divider>

          <div className="flex flex-wrap gap-4 mb-6">
            <Button
              onClick={handleDryRun}
              loading={dryRunMutation.isPending}
              icon={<Play size={16} />}
              className="flex items-center gap-2"
            >
              Run Dry Run Simulation
            </Button>

            <Popconfirm
              title="Export Data to Cloudchipr"
              description="This will push the current accumulated cost data to Cloudchipr. Continue?"
              onConfirm={handleExport}
              okText="Export"
              cancelText="Cancel"
            >
              <Button
                type="primary"
                loading={exportMutation.isPending}
                icon={<Upload size={16} />}
                className="flex items-center gap-2"
              >
                Export Data Now
              </Button>
            </Popconfirm>
          </div>

          {dryRunResult && (
            <div className="mt-6 animate-in fade-in slide-in-from-top-4 duration-300">
              <Alert
                message="Dry Run Results"
                description={
                  <div className="mt-2">
                    <p className="mb-2 text-gray-600">Simulation output for connection: {settings.connection_id}</p>
                    <pre className="bg-gray-50 p-4 rounded-md border border-gray-200 overflow-x-auto text-xs font-mono text-gray-800">
                      {dryRunResult}
                    </pre>
                  </div>
                }
                type="info"
                showIcon
                icon={<CheckCircle className="text-blue-500" />}
              />
            </div>
          )}
        </Card>
      </div>

      <CloudchiprUpdateModal
        open={isEditModalOpen}
        onOk={handleEditModalOk}
        onCancel={handleEditModalCancel}
        settings={settings}
      />

      <DeleteResourceModal
        isOpen={isDeleteModalOpen}
        title="Delete Cloudchipr Integration?"
        message="Are you sure you want to delete this Cloudchipr integration? All associated settings and configurations will be permanently removed."
        resourceInformationTitle="Integration Details"
        resourceInformation={[
          {
            label: "Connection ID",
            value: settings.connection_id,
            code: true,
          },
          {
            label: "Timezone",
            value: settings.timezone || "Default (UTC)",
          },
        ]}
        onCancel={handleDeleteCancel}
        onOk={handleDeleteConfirm}
        confirmLoading={deleteMutation.isPending}
      />
    </>
  );
}
